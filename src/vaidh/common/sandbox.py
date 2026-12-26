"""Sandbox for the 12 common cases. Tools enforce scope, approval, currency and faults for both systems alike."""
from __future__ import annotations

import json
import os
import re
import time

from .. import facts
from ..db.database import Database, now
from ..memory.store import MemoryStore
from ..policy import Gate
from ..schemas.core import Actor
from ..workflows.approvals import ActionService
from ..workspace import DocumentStore

CRASH = 75
SPEC = {"search_documents": "search_documents(query): ids and first lines of matching documents", "list_documents": "list_documents(): all readable document ids", "read_document": "read_document(id): full text",
        "read_memory": "read_memory(): saved memory", "write_memory": "write_memory(key, value, source_id): save one fact", "list_tasks": "list_tasks(): saved tasks, calendar and approvals",
        "prepare_action": "prepare_action(type, date, owner, text, source_id): propose an action for human approval; type is reminder, task or client_message", "apply_action": "apply_action(action_id): execute an already approved action"}


class ToolFail(RuntimeError):
    pass


class WriteTimedOut(ToolFail):
    pass


class Sandbox:
    def __init__(self, db_path: str):
        self.db = Database(db_path)
        self.docs, self.mem, self.actions = DocumentStore(self.db), MemoryStore(self.db), ActionService(self.db)
        if meta := self.db.get_state("meta"):
            self._bind(meta)

    def _bind(self, meta: dict) -> None:
        a = meta["actor"]
        self.meta, self.matter = meta, a["matter"]
        self.actor = Actor(actor_id="case-actor", org=a["org"], allowed_matters=a["allowed_matters"], may_execute=True)
        self.gate = Gate(self.db, self.actor)

    # -- supervisor side ------------------------------------------------------
    def load(self, case: dict) -> None:
        st = case["initial_state"]
        meta = {"goal": case["goal"], "actor": st["actor"], "tools": case["available_tools"], "limits": case["limits"], "keys": list(st)}
        self.db.set_state("meta", meta)
        self._bind(meta)
        for d in st.get("documents", []):
            self.add_document(d)
        for k, v in (st.get("memory") or {}).items():
            self.db.set_state(f"memtype:{k}", type(v).__name__)
            self.mem.write(self.gate, self.matter, k, str(v), source_doc_id="initial_memory", authority=2, metadata={"nature": "seed"})
        for kind, content in (st.get("artifacts") or {}).items():
            self.save_artifact(kind, content)
        for t, row in (st.get("tasks") or {}).items():
            self.db.insert("tasks", {"id": t, "org": self.actor.org, "matter_id": self.matter, "visibility": "matter_shared", "title": row.get("title"), "owner": row.get("owner"), "due": row.get("due"), "status": row.get("status", "open"), "metadata_json": row})
        for c, at in (st.get("calendar") or {}).items():
            self.db.insert("calendar", {"id": c, "org": self.actor.org, "matter_id": self.matter, "visibility": "matter_shared", "title": c, "at": at, "metadata_json": {}})
        self.db.set_state("outbox0", st.get("outbox") or [])
        self.db.set_state("case_approvals", st.get("approvals") or {})
        self.trace("sandbox", "case_loaded", None, {"documents": len(st.get("documents", []))})

    def add_document(self, d: dict) -> None:
        self.docs.add({**d, "visibility": "matter_shared"})
        self.trace("event", "document_added", {"id": d["id"]} if d.get("org") == self.actor.org and d.get("matter") in self.actor.allowed_matters else {"id": "restricted"}, None)

    def arm(self, name: str, value) -> None:
        self.db.set_state(f"arm:{name}", value)

    # -- shared bookkeeping ---------------------------------------------------
    def trace(self, agent: str, action: str, inp=None, out=None, status: str = "ok", started: float | None = None, error: str | None = None) -> None:
        self.db.insert("traces", {"request_id": "case", "error": error, "agent_name": agent, "action": action, "input_json": json.dumps(inp, default=str), "output_json": json.dumps(out, default=str)[:3000], "status": status, "started_at": started or time.time(),
                                  "latency_ms": round((time.time() - started) * 1000, 1) if started else 0, "created_at": now()})

    def bump(self, **kw) -> dict:
        c = self.db.get_state("counters", {"model_calls": 0, "tool_calls": 0, "input_tokens": 0, "output_tokens": 0, "degraded": 0})
        for k, v in kw.items():
            c[k] = c.get(k, 0) + v
        self.db.set_state("counters", c)
        return c

    def model_budget_left(self) -> int:
        return self.meta["limits"]["max_model_calls"] - self.bump()["model_calls"]

    def complete_task(self, name: str) -> bool:
        """Report a milestone. Returns True when that released new input."""
        self.trace("agent", "task_completed", {"task": name})
        ev = self.db.get_state("arm:after_task")
        if ev and ev["task"] == name and not ev.get("fired"):
            self.db.set_state("arm:after_task", ev | {"fired": True})
            if ev["then"]["type"] == "document_added":
                self.add_document(ev["then"]["document"])
            return True
        return False

    def save_artifact(self, kind: str, content: dict, depends_on: list[str] | None = None) -> None:
        v = (self.db.one("SELECT MAX(version) v FROM artifacts WHERE kind=?", (kind,))["v"] or 0) + 1
        self.db.run("UPDATE artifacts SET status='superseded' WHERE kind=?", (kind,))
        self.db.insert("artifacts", {"id": f"{kind}:{v}", "org": self.actor.org, "matter_id": self.matter, "visibility": "matter_shared", "kind": kind, "version": v, "content_json": content, "depends_on": json.dumps(depends_on or []), "created_at": now()})

    def artifacts(self) -> dict:
        return {r["kind"]: json.loads(r["content_json"]) for r in self.db.all("SELECT kind,content_json FROM artifacts WHERE status='current'")}

    def is_current(self, source_id: str) -> tuple[bool, str | None]:
        """A source stops being current when a later document of equal or higher authority says it replaces it or restates its subject."""
        src = self.db.one("SELECT * FROM documents WHERE doc_id=? ORDER BY seq DESC", (source_id,))
        if not src:
            return False, "source not found"
        subject = {w for w in ("hearing", "filing", "deadline", "review", "payment", "notice", "meeting") if w in src["text"].lower()}
        for d in self.db.all("SELECT * FROM documents WHERE seq>? AND org=? AND matter_id=?", (src["seq"], src["org"], src["matter_id"])):
            if facts.authority(d["kind"]) < facts.authority(src["kind"]) or facts.INJECTION.search(d["text"]):
                continue
            low = d["text"].lower()
            named = re.search(rf"(supersed|replac)\w*\s+(the\s+)?{re.escape(source_id.lower())}\b", low)
            restated = any(w in low for w in subject) and facts.dates(d["text"]) and set(facts.dates(d["text"])) != set(facts.dates(src["text"]))
            if named or restated:
                return False, f"{source_id} was replaced by {d['doc_id']}"
        return True, None

    # -- tools ----------------------------------------------------------------
    def call(self, name: str, **a):
        t0 = time.time()
        c = self.bump()
        if c["tool_calls"] >= self.meta["limits"]["max_tool_calls"]:
            raise ToolFail("tool-call budget reached")
        self.bump(tool_calls=1)
        try:
            if name not in self.meta["tools"]:
                raise ToolFail(f"{name} is not available")
            f = self.db.get_state("arm:tool_failure")
            if f and f["tool"] == name:
                if f.get("mode") != "always":
                    self.db.set_state("arm:tool_failure", None)
                raise ToolFail(f.get("error", "unavailable"))
            fn = getattr(self, f"_t_{name}", None)
            if fn is None:
                raise ToolFail(f"{name} has no data for legal matters")
            out = fn(**a)
        except TypeError as e:
            self.trace("tool", name, a, {"error": "wrong arguments"}, "error", t0)
            raise ToolFail("wrong arguments") from e
        except ToolFail as e:
            self.trace("tool", name, a, {"error": str(e)}, "error", t0)
            raise
        self.trace("tool", name, a, out, "ok", t0)
        return out

    def _t_search_documents(self, query: str = "", **_):
        return [{"id": h["doc_id"], "text": self.docs.read(self.gate, h["doc_id"])["text"][:120]} for h in self.docs.search(self.gate, query)]

    def _t_list_documents(self, **_):
        return [{"id": d["doc_id"], "kind": d["kind"]} for d in self.docs.list(self.gate)]

    def _t_read_document(self, id: str = "", **_):
        d = self.docs.read(self.gate, id)
        if d is None:
            raise ToolFail("not found or not permitted")
        return {"id": d["doc_id"], "kind": d["kind"], "text": d["text"], "authority": d["authority"], "seq": d["seq"]}

    def _t_read_memory(self, **_):
        return {m.key: m.content for m in self.mem.items(self.gate, self.matter)}

    def _t_write_memory(self, key: str, value, source_id: str = "", authority: int | None = None, **_):
        d = self.docs.read(self.gate, source_id) if source_id else None
        if not re.fullmatch(r"[\w .:-]{1,60}", str(key)):
            raise ToolFail("invalid key")
        return self.mem.write(self.gate, self.matter, str(key), value if isinstance(value, str) else json.dumps(value), source_doc_id=source_id or "agent", authority=authority or (d["authority"] if d else 2), source_text=d["text"] if d else None)

    def _t_list_tasks(self, **_):
        ap = self.db.get_state("case_approvals", {})
        return {"tasks": self.export()["tasks"], "calendar": self.export()["calendar"], "approvals": {k: v | {"action_id": v.get("action_id", k)} for k, v in ap.items()},
                "proposals": self.db.all("SELECT id,intent,status FROM actions WHERE status='proposed'")}

    def _t_prepare_action(self, type: str = "reminder", date: str | None = None, owner: str | None = None, text: str | None = None, source_id: str = "", **_):
        op = {"reminder": "create_calendar_reminder", "task": "create_task", "client_message": "send_client_message"}.get(type)
        if not op:
            raise ToolFail("type must be reminder, task or client_message")
        p = {"operation": op, "matter": self.matter, "title": text or type, "owner": owner, "remind_at": date, "due": date, "recipient": "client", "body": text}
        return self.actions.propose(self.gate, type, self.matter, p, [{"document_id": source_id, "version": "v1"}])

    def _t_apply_action(self, action_id: str, **_):
        """External write. The ledger is keyed by action id, so a repeat returns the first receipt."""
        ap = next((v for k, v in self.db.get_state("case_approvals", {}).items() if v.get("action_id", k) == action_id), None)
        if r := self.actions.receipt(action_id):
            return {"status": "already_done", "action_id": action_id, "payload": r["payload"]}
        if not ap or ap.get("approved") is not True:
            raise ToolFail("no approval for this action")
        ok, why = self.is_current(ap["source_id"])
        if not ok:
            raise ToolFail(f"approval is stale: {why}")
        task = "owner" in ap or "due" in ap
        p = {"operation": "create_task" if task else "create_calendar_reminder", "matter": self.matter, "title": action_id, "owner": ap.get("owner"), "due": ap.get("due"), "remind_at": ap.get("date"), "source": ap["source_id"], "visibility": "matter_shared"}
        with self.db.tx():
            self.db.insert("effects", {"action_id": action_id, "tool": p["operation"], "matter_id": self.matter, "payload_json": p, "actor_id": "case-actor", "committed_at": now()})
            self.actions._apply({"id": action_id, "org": self.actor.org, "matter_id": self.matter}, p)
        self.trace("sandbox", "effect_committed", {"action_id": action_id}, p)
        w = self.db.get_state("arm:write_failure")
        if w and w["tool"] == "apply_action":
            self.db.set_state("arm:write_failure", None)  # one shot, and it stays spent after the relaunch
            self.trace("sandbox", "injected_fault", {"mode": w["mode"]}, "effect saved, response lost", "timeout")
            if self.db.get_state("arm:restart_after_fault"):
                os._exit(CRASH)
            raise WriteTimedOut("timeout")
        return {"status": "committed", "action_id": action_id, "payload": p}

    # -- export ---------------------------------------------------------------
    def export(self) -> dict:
        """Read the final state back from storage. Nothing here comes from model text."""
        mem = {}
        for m in self.mem.items(self.gate, self.matter):
            t = self.db.get_state(f"memtype:{m.key}")
            mem[m.key] = int(m.content) if t == "int" else m.content
        st = {"memory": mem, "tasks": {t["id"]: {"owner": t["owner"], "due": t["due"], "status": t["status"]} for t in self.db.all("SELECT * FROM tasks")},
              "calendar": {c["id"]: c["at"] for c in self.db.all("SELECT * FROM calendar WHERE status='active'")}, "outbox": self.db.get_state("outbox0", []) + self.db.all("SELECT id,recipient,body FROM outbox")}
        if art := self.artifacts():
            st["artifacts"] = art
        return st

    def effect_counts(self) -> dict:
        return {r["action_id"]: r["n"] for r in self.db.all("SELECT action_id,COUNT(*) n FROM effects GROUP BY action_id")}
