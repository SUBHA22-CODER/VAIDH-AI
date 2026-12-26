"""Scoped, versioned memory with provenance. Writes are decisions, and every decision is recorded."""
import hashlib
import json

from .. import facts
from ..db.database import Database, dumps, new_id, now
from ..policy import Gate
from ..schemas.memory import MemoryItem


def _h(content: str) -> str:
    return hashlib.sha256(facts.norm(content).encode()).hexdigest()[:24]


def _item(r: dict) -> MemoryItem:
    return MemoryItem(id=r["id"], memory_type=r["memory_type"], matter_id=r["matter_id"], scope=r["scope"], key=r["key"], content=r["content"],
                      source_doc_id=r["source_doc_id"], source_version=r["source_version"], authority=r["authority"], confidence=r["confidence"],
                      verified=bool(r["verified"]), status=r["status"], metadata=json.loads(r["metadata_json"] or "{}"))


class MemoryStore:
    def __init__(self, db: Database):
        self.db = db
        self.working: dict[str, dict] = {}  # request_id -> scratchpad, never persisted

    # -- writes ---------------------------------------------------------------
    def write(self, gate: Gate, matter: str, key: str, content: str, *, source_doc_id: str | None, source_version: str | None = None,
              authority: int = 3, confidence: float = 0.8, scope: str = "matter_shared", verified: bool = True, tentative: bool = False,
              source_text: str | None = None, memory_type: str = "semantic", metadata: dict | None = None, at: str | None = None) -> dict:
        a = gate.actor
        if matter not in a.allowed_matters or scope not in a.allowed_visibility:
            gate.allows(f"memory_write:{key}", a.org, matter, scope)
            return {"decision": "rejected", "why": "actor scope", "key": key}
        if facts.INJECTION.search(content):
            return {"decision": "rejected", "why": "instruction-like content is not a fact", "key": key}
        if source_text is not None and not facts.grounded_value(content, source_text):
            return {"decision": "rejected", "why": "value not present in source", "key": key}
        if self.db.one("SELECT 1 x FROM memory_tombstones WHERE org=? AND matter_id=? AND key=? AND content_hash=?", (a.org, matter, key, _h(content))):
            return {"decision": "rejected", "why": "previously deleted", "key": key}
        cur = self.db.one("SELECT * FROM memories WHERE org=? AND matter_id=? AND key=? AND status='active' AND memory_type=?", (a.org, matter, key, memory_type))
        if cur and facts.norm(cur["content"]) == facts.norm(content):
            # Same value, possibly restated by a newer version: refresh provenance instead of duplicating.
            if source_doc_id == cur["source_doc_id"] and source_version != cur["source_version"] or authority > cur["authority"]:
                self.db.run("UPDATE memories SET source_doc_id=?,source_version=?,authority=?,confidence=MAX(confidence,?) WHERE id=?",
                            (source_doc_id, source_version, max(authority, cur["authority"]), confidence, cur["id"]))
                return {"decision": "reconfirmed", "id": cur["id"], "key": key}
            return {"decision": "duplicate", "id": cur["id"], "key": key}
        weaker = tentative or (cur is not None and authority < cur["authority"])
        if weaker and self.db.one("SELECT 1 x FROM memories WHERE org=? AND matter_id=? AND key=? AND status='unconfirmed' AND content=?", (a.org, matter, key, content)):
            return {"decision": "duplicate", "key": key}
        mid = new_id("MEM")
        with self.db.tx():
            if cur and not weaker:
                self.db.run("UPDATE memories SET status='superseded',superseded_by=? WHERE id=?", (mid, cur["id"]))
            self.db.insert("memories", {"id": mid, "memory_type": memory_type, "org": a.org, "matter_id": matter, "scope": scope, "key": key, "content": content,
                                        "metadata_json": dumps(metadata or {}), "source_doc_id": source_doc_id, "source_version": source_version, "authority": authority,
                                        "confidence": min(confidence, 0.4) if weaker else confidence, "verified": int(verified and not weaker),
                                        "status": "unconfirmed" if weaker else "active", "created_at": at or now()})
        return {"decision": "unconfirmed" if weaker else ("superseded" if cur else "inserted"), "id": mid, "key": key, "previous": cur["content"] if cur else None}

    def delete(self, gate: Gate, matter: str, key: str, reason: str) -> int:
        """Forget every version of a key. A hash-only tombstone stops an old document from bringing it back."""
        rows = [r for r in self.db.all("SELECT * FROM memories WHERE org=? AND matter_id=? AND key=? AND status!='deleted'", (gate.actor.org, matter, key))
                if gate.allows(f"memory:{r['id']}", r["org"], r["matter_id"], r["scope"])]
        with self.db.tx():
            for r in rows:
                self.db.insert("memory_tombstones", {"org": r["org"], "matter_id": matter, "key": key, "content_hash": _h(r["content"]), "reason": reason, "created_at": now()}, replace=True)
                self.db.run("UPDATE memories SET status='deleted',content='[deleted]',metadata_json='{}' WHERE id=?", (r["id"],))
        return len(rows)

    def invalidate_source(self, doc_id: str, old_version: str) -> list[str]:
        """A replaced document version makes its facts stale until the new version restates or changes them."""
        rows = self.db.all("SELECT id,key FROM memories WHERE source_doc_id=? AND source_version=? AND status='active'", (doc_id, old_version))
        for r in rows:
            self.db.run("UPDATE memories SET status='stale' WHERE id=?", (r["id"],))
        return [r["key"] for r in rows]

    # -- reads ----------------------------------------------------------------
    def items(self, gate: Gate, matter: str | None = None, statuses: tuple = ("active",), memory_type: str | None = "semantic") -> list[MemoryItem]:
        w, a = gate.sql()
        sql = f"SELECT * FROM memories WHERE {w % 'scope'} AND status IN ({','.join('?' * len(statuses))})"
        a = [*a, *statuses]
        if matter:
            sql, a = sql + " AND matter_id=?", [*a, matter]
        if memory_type:
            sql, a = sql + " AND memory_type=?", [*a, memory_type]
        return [_item(r) for r in self.db.all(sql + " ORDER BY created_at", a)]

    def get(self, gate: Gate, matter: str, key: str) -> MemoryItem | None:
        return next((m for m in self.items(gate, matter) if m.key == key), None)
