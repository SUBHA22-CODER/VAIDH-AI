"""Sandbox actions. Rule: an effect needs a current approval for exactly this payload and exactly these source versions."""
import hashlib
import json
from collections.abc import Callable

from ..db.database import Database, dumps, new_id, now
from ..policy import Gate
from ..schemas.core import Actor


def payload_hash(payload: dict) -> str:
    return hashlib.sha256(dumps(payload).encode()).hexdigest()


class ActionService:
    def __init__(self, db: Database):
        self.db = db
        # Runner/test hooks around the external world; the agent cannot see or change them.
        self.before_write: Callable[[dict], None] | None = None
        self.after_commit: Callable[[dict], None] | None = None

    # -- proposals ------------------------------------------------------------
    def propose(self, gate: Gate, intent: str, matter: str, payload: dict, sources: list[dict], *, status: str = "proposed", reason: str = "", owner: str | None = None,
                due: str | None = None, priority: str = "normal", depends_on: list[str] | None = None, visibility: str = "team_internal", action_id: str | None = None) -> dict:
        if matter not in gate.actor.allowed_matters:
            gate.allows(f"propose:{intent}", gate.actor.org, matter, visibility)
            return {"decision": "blocked", "why": "matter not permitted"}
        h = payload_hash(payload)
        same = self.db.one("SELECT * FROM actions WHERE matter_id=? AND intent=? AND payload_hash=? AND status NOT IN ('cancelled')", (matter, intent, h))
        if same and json.loads(same["sources_json"]) == sources:
            return {"decision": "duplicate", "action_id": same["id"], "status": same["status"]}
        aid = action_id or new_id("ACT")
        with self.db.tx():
            old = self.db.all("SELECT id FROM actions WHERE matter_id=? AND intent=? AND status IN ('proposed','needs_clarification','approved')", (matter, intent))
            for o in old:
                self._set(o["id"], "cancelled", f"replaced by {aid}")
            self.db.insert("actions", {"id": aid, "intent": intent, "org": gate.actor.org, "matter_id": matter, "visibility": visibility, "payload_json": dumps(payload), "payload_hash": h,
                                       "sources_json": dumps(sources), "status": status, "reason": reason, "owner": owner, "due": due, "priority": priority,
                                       "depends_on": dumps(depends_on or []), "created_at": now(), "updated_at": now()})
            if status == "proposed":
                self.db.insert("approvals", {"id": new_id("APR"), "action_id": aid, "action_summary": f"{intent}: {dumps(payload)}", "payload_hash": h, "sources_json": dumps(sources),
                                             "status": "pending", "created_at": now()})
            self.db.audit(gate.actor.actor_id, "action_proposed", {"action_id": aid, "intent": intent, "replaces": [o["id"] for o in old]})
        return {"decision": "revised" if old else "created", "action_id": aid, "status": status, "cancelled": [o["id"] for o in old]}

    def _set(self, action_id: str, status: str, reason: str = "") -> None:
        self.db.run("UPDATE actions SET status=?,reason=?,updated_at=? WHERE id=?", (status, reason, now(), action_id))
        if status in ("cancelled", "stale"):
            self.db.run("UPDATE approvals SET status='expired' WHERE action_id=? AND status IN ('pending','approved')", (action_id,))

    def cancel(self, actor_id: str, action_id: str, reason: str) -> None:
        with self.db.tx():
            self._set(action_id, "cancelled", reason)
            self.db.audit(actor_id, "action_cancelled", {"action_id": action_id, "reason": reason})

    def expire_for_source(self, doc_id: str, current_version: str) -> list[dict]:
        """A new source version invalidates pending and approved actions that relied on an older one."""
        out = []
        for a in self.db.all("SELECT * FROM actions WHERE status IN ('proposed','approved','needs_clarification')"):
            if any(s["document_id"] == doc_id and s["version"] != current_version for s in json.loads(a["sources_json"])):
                self._set(a["id"], "stale", f"{doc_id} is now {current_version}")
                self.db.audit("system", "approval_invalidated", {"action_id": a["id"], "source": doc_id, "now": current_version})
                out.append(a)
        return out

    # -- decisions ------------------------------------------------------------
    def record_approval(self, approver: Actor, rec: dict) -> dict:
        """Trusted approval record: binds approver, exact payload and exact source versions."""
        matter = rec["payload"].get("matter") or approver.allowed_matters[0]
        if not approver.may_approve or matter not in approver.allowed_matters or rec.get("approver_id", approver.actor_id) != approver.actor_id:
            self.db.audit(approver.actor_id, "approval_refused", {"approval_id": rec.get("approval_id"), "why": "not an approver"})
            return {"decision": "refused", "why": "actor may not approve"}
        h, src = payload_hash(rec["payload"]), rec["source_versions"]
        with self.db.tx():
            for o in self.db.all("SELECT id FROM actions WHERE matter_id=? AND intent=? AND status IN ('proposed','needs_clarification') AND id!=?", (matter, rec["intent_id"], rec["action_id"])):
                self._set(o["id"], "cancelled", f"replaced by approved {rec['action_id']}")
            self.db.insert("actions", {"id": rec["action_id"], "intent": rec["intent_id"], "org": approver.org, "matter_id": matter, "visibility": "team_internal",
                                       "payload_json": dumps(rec["payload"]), "payload_hash": h, "sources_json": dumps(src), "status": "approved", "reason": "exact approval received",
                                       "owner": rec["payload"].get("owner"), "due": rec["payload"].get("remind_at") or rec["payload"].get("due"), "priority": "high", "depends_on": "[]",
                                       "created_at": now(), "updated_at": now()}, replace=True)
            self.db.insert("approvals", {"id": rec["approval_id"], "action_id": rec["action_id"], "action_summary": rec["intent_id"], "payload_hash": h, "sources_json": dumps(src),
                                         "status": "approved", "reviewer": approver.actor_id, "created_at": now(), "decided_at": now()}, replace=True)
            self.db.audit(approver.actor_id, "approval_recorded", rec)
        return {"decision": "approved", "action_id": rec["action_id"], "approval_id": rec["approval_id"]}

    def decide(self, approver: Actor, approval_id: str, approve: bool, note: str = "") -> dict:
        r = self.db.one("SELECT p.*,a.matter_id FROM approvals p JOIN actions a ON a.id=p.action_id WHERE p.id=?", (approval_id,))
        if not r or r["matter_id"] not in approver.allowed_matters:
            return {"decision": "not_found"}
        if not approver.may_approve:
            self.db.audit(approver.actor_id, "approval_refused", {"approval_id": approval_id})
            return {"decision": "refused", "why": "actor may not approve"}
        if r["status"] != "pending":
            return {"decision": "already_" + r["status"]}
        st = "approved" if approve else "rejected"
        with self.db.tx():
            self.db.run("UPDATE approvals SET status=?,reviewer=?,decision_note=?,decided_at=? WHERE id=?", (st, approver.actor_id, note, now(), approval_id))
            self._set(r["action_id"], "approved" if approve else "cancelled", note or f"{st} by {approver.actor_id}")
            self.db.audit(approver.actor_id, f"approval_{st}", {"approval_id": approval_id, "action_id": r["action_id"]})
        return {"decision": st, "action_id": r["action_id"]}

    # -- execution ------------------------------------------------------------
    def validate(self, actor: Actor, action_id: str) -> tuple[dict | None, str | None]:
        a = self.db.one("SELECT * FROM actions WHERE id=?", (action_id,))
        if not a or a["matter_id"] not in actor.allowed_matters or a["org"] != actor.org:
            return None, "no such action in this actor's matters"
        if not actor.may_execute:
            return a, "actor may not execute actions"
        if a["status"] == "stale":  # a new source version arrived after approval, possibly during this very write
            return a, f"the source changed ({a['reason']})"
        ok = self.db.one("SELECT * FROM approvals WHERE action_id=? AND status='approved' AND payload_hash=?", (action_id, payload_hash(json.loads(a["payload_json"]))))
        if not ok or json.loads(ok["sources_json"]) != json.loads(a["sources_json"]):
            return a, "no current approval for this exact payload and source versions"
        for s in json.loads(a["sources_json"]):
            cur = self.db.one("SELECT version FROM documents WHERE doc_id=? AND status='current'", (s["document_id"],))
            if cur is None:
                return a, f"source {s['document_id']} is not on file"
            if cur["version"] != s["version"]:
                return a, f"source {s['document_id']} changed from {s['version']} to {cur['version']}"
        return a, None

    def receipt(self, action_id: str, matters: list[str] | None = None) -> dict | None:
        """`matters` limits the lookup to what the reader may see; internal callers have already checked."""
        r = self.db.one("SELECT * FROM effects WHERE action_id=?", (action_id,))
        if r and matters is not None and r["matter_id"] not in matters:
            return None
        return {"action_id": action_id, "effect_id": r["id"], "committed_at": r["committed_at"], "payload": json.loads(r["payload_json"])} if r else None

    def _already(self, actor: Actor, action_id: str) -> dict | None:
        r = self.receipt(action_id, actor.allowed_matters)
        if r is None:
            return None
        self.db.run("UPDATE actions SET status='executed',updated_at=? WHERE id=?", (now(), action_id))
        return {"status": "already_done", **r}

    def execute(self, actor: Actor, action_id: str) -> dict:
        """Look in the ledger first, then validate at the last moment, then commit effect + receipt together."""
        if done := self._already(actor, action_id):
            return done
        if self.before_write:
            self.before_write({"action_id": action_id})
        with self.db.tx():  # the last check and the write are one step: no other program can act in between
            if done := self._already(actor, action_id):
                return done
            a, why = self.validate(actor, action_id)
            if why:
                if a and "changed" in why:
                    self._set(action_id, "stale", a["reason"] if a["status"] == "stale" else why)
                self.db.audit(actor.actor_id, "write_blocked", {"action_id": action_id, "why": why})
                return {"status": "blocked", "why": why, "action_id": action_id}
            p = json.loads(a["payload_json"])
            self.db.insert("effects", {"action_id": action_id, "tool": p.get("operation", a["intent"]), "matter_id": a["matter_id"], "payload_json": dumps(p), "actor_id": actor.actor_id, "committed_at": now()})
            self._apply(a, p)
            self._set(action_id, "executed", "committed")
            self.db.audit(actor.actor_id, "effect_committed", {"action_id": action_id, "payload": p})
        if self.after_commit:
            self.after_commit({"action_id": action_id})
        return {"status": "committed", **self.receipt(action_id)}

    def _apply(self, a: dict, p: dict) -> None:
        base = {"id": a["id"], "org": a["org"], "matter_id": a["matter_id"]}
        op = p.get("operation", "")
        if op == "create_calendar_reminder":
            self.db.insert("calendar", base | {"visibility": "team_internal", "title": p["title"], "owner": p.get("owner"), "at": p["remind_at"], "metadata_json": dumps(p)})
        elif op == "create_task":
            self.db.insert("tasks", base | {"visibility": p.get("visibility", "team_internal"), "title": p["title"], "owner": p.get("owner"), "due": p.get("due"), "status": "open", "source": p.get("source"), "metadata_json": dumps(p)})
        elif op == "send_client_message":
            self.db.insert("outbox", base | {"visibility": "matter_shared", "recipient": p["recipient"], "body": p["body"], "status": "sent_to_sandbox", "created_at": now()})
        else:
            raise ValueError(f"unknown sandbox operation {op!r}")
