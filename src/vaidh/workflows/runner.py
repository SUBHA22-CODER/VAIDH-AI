"""Durable workflows: every step is checkpointed, keyed, resumable and audited."""
import inspect
import json
import logging
import sqlite3
from collections.abc import Callable

from ..db.database import Database, dumps, new_id, now
from .tools import ToolError, TransientToolError, WriteTimeout


class WaitForApproval(Exception):
    def __init__(self, action_id: str):
        self.action_id = action_id


class WorkflowRunner:
    """`definitions[type] = [(step_name, fn, compensate|None), ...]`; fn(state) -> dict merged into state."""

    def __init__(self, db: Database, definitions: dict[str, list[tuple[str, Callable, Callable | None]]], max_attempts: int = 3):
        self.db, self.defs, self.max_attempts = db, definitions, max_attempts

    def start(self, workflow_type: str, matter: str, key: str, state: dict) -> dict:
        ikey = f"{workflow_type}:{matter}:{key}"
        with self.db.tx():
            if w := self.db.one("SELECT * FROM workflows WHERE idempotency_key=?", (ikey,)):
                return w | {"duplicate": True}
            wid = new_id("WF")
            self.db.insert("workflows", {"id": wid, "idempotency_key": ikey, "matter_id": matter, "workflow_type": workflow_type, "status": "PENDING", "current_step": 0,
                                         "state_json": dumps(state), "created_at": now(), "updated_at": now()})
            for i, (name, _, _) in enumerate(self.defs[workflow_type]):
                self.db.insert("workflow_steps", {"id": new_id("ST"), "workflow_id": wid, "idx": i, "idempotency_key": f"{ikey}:{i}:{name}", "name": name, "status": "PENDING", "updated_at": now()})
            self.db.audit("system", "workflow_created", {"workflow_id": wid, "key": ikey})
        return self.get(wid) | {"duplicate": False}

    def get(self, wid: str) -> dict:
        return self.db.one("SELECT * FROM workflows WHERE id=?", (wid,))

    def _mark(self, wid: str, status: str, step: int, state: dict) -> None:
        self.db.run("UPDATE workflows SET status=?,current_step=?,state_json=?,updated_at=? WHERE id=?", (status, step, dumps(state), now(), wid))
        self.db.audit("system", "workflow_transition", {"workflow_id": wid, "status": status, "step": step})

    def _step(self, wid: str, i: int, status: str, out=None, err=None, attempt=False) -> None:
        self.db.run("UPDATE workflow_steps SET status=?,output_json=COALESCE(?,output_json),error=?,attempts=attempts+?,updated_at=? WHERE workflow_id=? AND idx=?",
                    (status, dumps(out) if out is not None else None, err, int(attempt), now(), wid, i))

    async def run(self, wid: str) -> dict:
        """Run or resume. Completed steps are never repeated; a step left RUNNING by a crash runs again, so steps must be idempotent."""
        w = self.get(wid)
        if w["status"] in ("COMPLETED", "COMPENSATED"):
            return w
        steps, state = self.defs[w["workflow_type"]], json.loads(w["state_json"])
        for i in range(w["current_step"], len(steps)):
            name, fn, _ = steps[i]
            self._mark(wid, "RUNNING", i, state)
            while True:
                self._step(wid, i, "RUNNING", attempt=True)
                try:
                    out = fn(state)
                    out = (await out if inspect.isawaitable(out) else out) or {}
                    break
                except WaitForApproval as e:
                    self._step(wid, i, "WAITING_APPROVAL")
                    self._mark(wid, "WAITING_APPROVAL", i, state | {"waiting_for": e.action_id})
                    return self.get(wid)
                except WriteTimeout as e:  # sent, no answer: the outcome is unknown, so stay resumable and let the ledger decide
                    self._step(wid, i, "UNKNOWN", err=str(e))
                    self._mark(wid, "RUNNING", i, state | {"unknown": str(e)})
                    return self.get(wid)
                except TransientToolError as e:
                    n = self.db.one("SELECT attempts FROM workflow_steps WHERE workflow_id=? AND idx=?", (wid, i))["attempts"]
                    if n >= self.max_attempts:
                        return self._fail(wid, i, state, str(e))
                except ToolError as e:
                    return self._fail(wid, i, state, str(e))
                except sqlite3.OperationalError:  # locked or full: nothing was decided, so the step can run again later
                    raise
                except Exception as e:  # a fault that will repeat: stop this workflow, or it would block every later recovery
                    logging.getLogger(__name__).exception("workflow %s, step %s", wid, name)
                    return self._fail(wid, i, state, f"internal error ({type(e).__name__})")
            state |= out
            with self.db.tx():
                self._step(wid, i, "COMPLETED", out)
                self._mark(wid, "RUNNING", i + 1, state)
        self._mark(wid, "COMPLETED", len(steps), state)
        return self.get(wid)

    def _fail(self, wid: str, i: int, state: dict, err: str) -> dict:
        self._step(wid, i, "FAILED", err=err)
        undone = False
        for j in range(i - 1, -1, -1):
            if comp := self.defs[self.get(wid)["workflow_type"]][j][2]:
                comp(state)
                self._step(wid, j, "COMPENSATED")
                undone = True
        self._mark(wid, "COMPENSATED" if undone else "FAILED", i, state | {"error": err})
        return self.get(wid)

    async def resume_all(self) -> list[dict]:
        return [await self.run(w["id"]) for w in self.db.all("SELECT id FROM workflows WHERE status IN ('PENDING','RUNNING')")]
