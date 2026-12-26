"""Proactive matter intelligence: notice a change, work out what it touches, propose the next step.

Three policies share the same code for ingestion, extraction and safety:
  reactive  - record the arrival, review only when a request needs it
  proactive - model-review every arrival
  adaptive  - free deterministic triage first; full review only when a change can affect saved work
"""
import json
import re
from datetime import date, datetime, timedelta

from .. import facts
from ..db.database import Database, dumps, now
from ..llm.client import LLMClient
from ..memory.store import MemoryStore
from ..orchestrator.matter_analyst import MatterAnalyst
from ..policy import Gate
from ..prompts import DEFAULTS
from ..schemas.core import Tier
from ..workspace import ArtifactStore, DocumentStore
from .approvals import ActionService
from .tools import Tracer

INTENTS = ["update_brief", "hearing_reminder", "confirm_date_with_client", "track_commitment", "assign_owner", "notify_client", "reschedule_all_tasks", "escalate_to_partner"]
IMPACT_SCHEMA = {"type": "object", "properties": {"material": {"type": "boolean"}, "proposals": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {
    "intent": {"type": "string", "enum": INTENTS}, "why": {"type": "string", "maxLength": 100}}, "required": ["intent", "why"], "additionalProperties": False}}},
    "required": ["material", "proposals"], "additionalProperties": False}


class Watcher:
    name = "matter_watcher"

    def __init__(self, db: Database, docs: DocumentStore, memory: MemoryStore, artifacts: ArtifactStore, actions: ActionService, analyst: MatterAnalyst, llm: LLMClient, tracer: Tracer):
        self.db, self.docs, self.memory, self.artifacts, self.actions, self.analyst, self.llm, self.tracer = db, docs, memory, artifacts, actions, analyst, llm, tracer

    # -- arrival (always runs; no model) --------------------------------------
    def arrive(self, d: dict, at: str | None = None) -> dict:
        """Idempotent. Safety consequences of a new version apply at once under every policy."""
        r = self.docs.add(d, at)
        ref = f"{r['doc_id']}:{r['version']}"
        if r["duplicate"]:
            return r | {"ref": ref}
        if r["late"]:  # history, already replaced by the version on file: it must not change facts or approvals
            self.db.insert("matter_events", {"id": f"EV-{ref}", "matter_id": d.get("matter"), "event_type": "late_old_version", "source_ref": ref, "payload_json": dumps(r), "detected_at": at or now(), "processed": 1})
            return r | {"ref": ref, "expired_actions": [], "stale_artifacts": []}
        r["expired_actions"] = [a["id"] for a in self.actions.expire_for_source(r["doc_id"], r["version"])]
        r["stale_artifacts"] = self.artifacts.mark_stale(r["doc_id"], r["supersedes"]) if r["supersedes"] else []
        self.db.insert("matter_events", {"id": f"EV-{ref}", "matter_id": d.get("matter"), "event_type": "new_version" if r["supersedes"] else "new_document", "source_ref": ref,
                                         "payload_json": dumps(r), "detected_at": at or now(), "processed": 0})
        return r | {"ref": ref}

    # -- triage (no model) ----------------------------------------------------
    def triage(self, gate: Gate, doc_id: str, version: str) -> dict:
        """Score 0-1: could this document change something we saved, promised or approved?"""
        d = self.docs.read(gate, doc_id, version)
        if d is None:
            return {"score": 0.0, "why": ["not permitted for this actor"]}
        why, s, low = [], 0.0, facts.norm(d["text"])
        if d["supersedes"]:
            s, why = s + 0.5, why + ["replaces an earlier version"]
        if d["authority"] >= facts.COURT_LEVEL:
            s, why = s + 0.5, why + ["court source"]
        if d["kind"] == "transcript":
            s, why = s + 0.4, why + ["may contain commitments"]
        ev = self.db.one("SELECT payload_json FROM matter_events WHERE id=?", (f"EV-{doc_id}:{version}",))
        if ev and (json.loads(ev["payload_json"]).get("expired_actions") or json.loads(ev["payload_json"]).get("stale_artifacts")):
            s, why = s + 0.4, why + ["invalidates saved work"]
        known = {m.key.split(":")[-1] for m in self.memory.items(gate, d["matter_id"])}
        dd = set(facts.dates(d["text"]))
        cur = self.memory.get(gate, d["matter_id"], "hearing")
        if "hearing" in low and dd and (cur is None or cur.content not in dd):
            s, why = s + 0.25, why + ["mentions a hearing date we do not hold"]
        touched = [k for k in known if k in {"bank_material", "research_note", "demand_letter"} and k.split("_")[0] in low]
        if touched and re.search(r"\b(cannot|can't|unable|delay|late|no longer|will not|won't|lost|earlier than)\b", low):
            s, why = s + 0.3, why + [f"may affect commitment {touched}"]
        return {"score": round(min(1.0, s), 2), "why": why, "authority": d["authority"], "kind": d["kind"]}

    # -- review ---------------------------------------------------------------
    async def review(self, gate: Gate, refs: list[tuple[str, str]], policy: str, threshold: float = 0.4) -> dict:
        out = {"policy": policy, "decisions": [], "proposals": [], "alerts": []}
        if policy == "reactive":
            out["decisions"] = [{"doc": f"{a}:{b}", "decision": "wait_for_request"} for a, b in refs]
            self.tracer.event(self.name, "window", {"docs": refs}, out)
            return out
        for doc_id, ver in refs:
            t = self.triage(gate, doc_id, ver)
            if policy == "adaptive" and t["score"] < threshold:
                out["decisions"].append({"doc": f"{doc_id}:{ver}", "decision": "defer", **t})
                continue
            ch = await self.analyst.process(gate, doc_id, ver)
            out["decisions"].append({"doc": f"{doc_id}:{ver}", "decision": "review", **t, "changed": [c["key"] for c in ch["changes"] if c["decision"] in ("inserted", "superseded")]})
            props = self.derive(gate, doc_id, ver, ch)
            if policy == "proactive":
                props += await self._model_review(gate, doc_id, ver, {p["intent"] for p in props})
            for p in props:
                r = self.actions.propose(gate, **{k: v for k, v in p.items()})
                if r["decision"] in ("created", "revised"):
                    out["proposals"].append({"intent": p["intent"], "status": r["status"], "action_id": r["action_id"], "reason": p["reason"], "doc": f"{doc_id}:{ver}", "owner": p.get("owner"), "due": p.get("due")})
            if a := self._alert(gate, doc_id, ver, t, ch, [p["intent"] for p in props]):
                out["alerts"].append(a)
            self.db.run("UPDATE matter_events SET processed=1 WHERE id=?", (f"EV-{doc_id}:{ver}",))
        self.tracer.event(self.name, "window", {"docs": refs, "policy": policy}, out)
        return out

    def derive(self, gate: Gate, doc_id: str, ver: str, ch: dict) -> list[dict]:
        """Checked facts -> proposals. No proposal is an approval."""
        d = self.docs.read(gate, doc_id, ver)
        if d is None:
            return []
        m, src, props = d["matter_id"], [{"document_id": doc_id, "version": ver}], []
        changed = [c for c in ch["changes"] if c["decision"] in ("inserted", "superseded")]
        for c in changed:
            if c["key"] == "hearing":
                props.append(self.reminder(gate, m))
            elif c["key"].startswith("commitment:"):
                meta = self.memory.get(gate, m, c["key"]).metadata
                if meta["status"] == "agreed" and meta["owner"] and meta["due"]:
                    props.append(dict(intent=f"track_commitment:{meta['object']}", matter=m, payload={"operation": "create_task", "matter": m, "title": c["value"].split(": ", 1)[1].split(", due")[0], "owner": meta["owner"],
                                      "due": meta["due"], "source": f"{doc_id}:{ver}", "visibility": "matter_shared"}, sources=src, owner=meta["owner"], due=meta["due"], reason="agreed in meeting; needs approval before it is saved"))
                elif meta["status"] == "open":
                    props.append(dict(intent=f"assign_owner:{meta['object']}", matter=m, payload={"question": f"Who can obtain: {meta['object'].replace('_', ' ')}?"}, sources=src, status="needs_clarification",
                                      reason="no owner was agreed"))
        brief = self.db.one("SELECT id,status FROM artifacts WHERE kind='brief' AND matter_id=? ORDER BY version DESC", (m,))
        if brief and changed and d["kind"] in ("pleading", "document", "transcript") and (d["supersedes"] or d["kind"] != "transcript"):
            props.append(dict(intent="update_brief", matter=m, payload={"artifact": brief["id"], "changed": sorted(c["key"] for c in changed)}, sources=src,
                              owner="arjun" if "arjun" in dumps(self.db.get_state("team", [])) else None, reason="the saved brief relies on a replaced or extended record"))
        unc = [c for c in ch["changes"] if c["key"] == "hearing" and c["decision"] == "unconfirmed"]
        cur = self.memory.get(gate, m, "hearing")
        if unc and cur and cur.content != unc[0]["value"]:
            props.append(dict(intent="confirm_date_with_client", matter=m, payload={"operation": "send_client_message", "matter": m, "recipient": "client", "body": f"The court has listed the hearing for {cur.content}. Please disregard {unc[0]['value']}."},
                              sources=[{"document_id": cur.source_doc_id, "version": cur.source_version}], reason="client holds a different, unconfirmed date"))
        return props

    def reminder(self, gate: Gate, matter: str) -> dict:
        """Build the hearing reminder from the court source plus the saved timing preference; ask if the preference is unknown."""
        h = self.memory.get(gate, matter, "hearing")
        base = dict(intent="hearing_reminder", matter=matter, priority="high")
        if h is None or h.authority < facts.COURT_LEVEL:
            return base | dict(payload={"question": "No court-confirmed hearing date is on file."}, sources=[], status="needs_clarification", reason="hearing not confirmed")
        src = [{"document_id": h.source_doc_id, "version": h.source_version}]
        pol = self.db.get_state(f"reminder_policy:{matter}")
        hearing_at = h.content + (f"T{h.metadata['time']}+05:30" if h.metadata.get("time") else "")  # an unknown time stays unknown, not midnight
        if not pol:
            return base | dict(payload={"question": f"When should the reminder for the {h.content} hearing be set?", "hearing_at": hearing_at}, sources=src, status="needs_clarification",
                               reason="court date known, reminder time not specified")
        day = date.fromisoformat(h.content) - timedelta(days=pol["calendar_days_before_confirmed_hearing"])
        row = self.db.one("SELECT title FROM matters WHERE id=?", (matter,))
        remind = f"{day.isoformat()}T{pol['local_time']}+05:30"
        return base | dict(payload={"operation": "create_calendar_reminder", "matter": matter, "title": f"Hearing preparation — {(row or {}).get('title', matter).split(' v')[0]}", "owner": pol.get("owner", "nisha"),
                                    "remind_at": remind, "hearing_at": hearing_at, "location": h.metadata.get("location")}, sources=src, owner=pol.get("owner", "nisha"), due=remind,
                           reason=f"{pol['local_time'][:5]} IST, {pol['calendar_days_before_confirmed_hearing']} day before the court-listed hearing")

    async def _model_review(self, gate: Gate, doc_id: str, ver: str, have: set[str]) -> list[dict]:
        d = self.docs.read(gate, doc_id, ver)
        if d is None:
            return []
        r = await self.llm.chat(DEFAULTS["impact_reviewer"], f"Already proposed: {sorted(have) or 'none'}\nIntents: {', '.join(INTENTS)}\nNew document ({d['kind']}):\n{d['text'][:1600]}", tier=Tier.REASONING,
                                max_tokens=170, schema=IMPACT_SCHEMA, purpose="impact_reviewer", offline={"material": False, "proposals": []})
        base = {h.split(":")[0] for h in have}
        return [dict(intent=p["intent"], matter=d["matter_id"], payload={"note": p["why"]}, sources=[{"document_id": doc_id, "version": ver}], status="needs_clarification", reason=p["why"])
                for p in (r.data or {}).get("proposals", []) if p["intent"] not in base]

    def _alert(self, gate: Gate, doc_id: str, ver: str, t: dict, ch: dict, intents: list[str]) -> dict | None:
        ev = json.loads(self.db.one("SELECT payload_json FROM matter_events WHERE id=?", (f"EV-{doc_id}:{ver}",))["payload_json"])
        changed = [c for c in ch["changes"] if c["decision"] in ("superseded", "inserted", "unconfirmed")]
        if not changed and not ev.get("expired_actions"):
            return None
        d = self.docs.read(gate, doc_id, ver)
        sev = "high" if ev.get("expired_actions") or (d["authority"] >= 5 and any(c["key"] == "hearing" for c in changed)) else "medium" if d["supersedes"] or any(c["decision"] == "superseded" for c in changed) else "low"
        a = {"id": f"AL-{doc_id}:{ver}", "org": d["org"], "matter_id": d["matter_id"], "visibility": "team_internal", "severity": sev,
             "change_type": "document_replaced" if d["supersedes"] else "document_added",
             "summary": f"{doc_id} {ver}: " + "; ".join(f"{c['key']} {'changed from ' + c['previous'] + ' to' if c.get('previous') else 'is'} {c['value']}" + (" (unconfirmed)" if c["decision"] == "unconfirmed" else "") for c in changed[:4]),
             "affected_json": {"memory": [c["key"] for c in changed] , "actions": ev.get("expired_actions", []), "artifacts": ev.get("stale_artifacts", []), "documents": [f"{doc_id}:{d['supersedes']}"] if d["supersedes"] else []},
             "evidence_json": [{"document_id": doc_id, "version": ver}], "recommended_action": ", ".join(intents) or "no action needed", "created_at": d["delivered_at"]}
        self.db.insert("alerts", a, replace=True)
        return a

    def upcoming(self, gate: Gate, today: str, days: int = 7) -> list[dict]:
        """Open tasks and reminders falling due soon, soonest first."""
        w, a = gate.sql()
        lim = (datetime.fromisoformat(today) + timedelta(days=days)).date().isoformat()
        rows = self.db.all(f"SELECT id,title,owner,due AS at,'task' AS type FROM tasks WHERE {w % 'visibility'} AND status='open' AND due<=? UNION ALL "
                           f"SELECT id,title,owner,at,'calendar' FROM calendar WHERE {w % 'visibility'} AND status='active' AND substr(at,1,10)<=?", [*a, lim, *a, lim])
        return sorted(rows, key=lambda r: r["at"])
