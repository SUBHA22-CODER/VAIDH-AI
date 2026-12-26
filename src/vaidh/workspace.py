"""Matter documents and artifacts behind the access gate."""
from __future__ import annotations

import hashlib
import json
import re

from . import facts
from .db.database import Database, new_id, now
from .policy import AccessDenied, Gate, combine


def version_number(v: str | None) -> int | None:
    m = re.fullmatch(r"v?(\d+)", v or "", re.I)
    return int(m.group(1)) if m else None


class DocumentStore:
    def __init__(self, db: Database):
        self.db = db

    def add(self, d: dict, at: str | None = None) -> dict:
        """Insert one version. Older versions stay readable but lose `current` status. Redelivery is a no-op.
        An older version that arrives after a newer one is filed as history: it never becomes current."""
        doc_id, ver = d.get("document_id") or d["id"], d.get("version", "v1")
        sha = hashlib.sha256(d["text"].encode()).hexdigest()
        if have := self.db.one("SELECT sha256 FROM documents WHERE doc_id=? AND version=?", (doc_id, ver)):
            return {"doc_id": doc_id, "version": ver, "duplicate": True, "conflict": have["sha256"] != sha}  # same version, other words: keep what is on file and say so
        if self.db.one("SELECT 1 x FROM documents WHERE doc_id=? AND (org IS NOT ? OR matter_id IS NOT ?)", (doc_id, d.get("org"), d.get("matter"))):
            raise AccessDenied(f"document id {doc_id} belongs to another matter")
        prev = self.db.one("SELECT version FROM documents WHERE doc_id=? AND status='current' ORDER BY seq DESC", (doc_id,))
        new_n, cur_n = version_number(ver), version_number(prev and prev["version"])
        late = new_n is not None and cur_n is not None and new_n < cur_n
        seq = (self.db.one("SELECT COALESCE(MAX(seq),0) m FROM documents")["m"]) + 1
        kind = d.get("kind") or ("transcript" if "transcript" in d["text"][:300].lower() else "pleading" if any(w in d["text"][:200].lower() for w in ("petition", "response")) else "document")
        with self.db.tx():
            if prev and not late:
                self.db.run("UPDATE documents SET status='superseded' WHERE doc_id=?", (doc_id,))
            self.db.insert("documents", {"doc_id": doc_id, "version": ver, "org": d.get("org"), "matter_id": d.get("matter"), "visibility": d.get("visibility", "matter_shared"),
                                         "kind": kind, "text": d["text"], "sha256": sha, "status": "superseded" if late else "current",
                                         "supersedes": prev["version"] if prev and not late else None, "seq": seq, "metadata_json": {}, "delivered_at": at or now()})
            self.db.insert("documents_fts", {"text": d["text"], "doc_id": doc_id, "version": ver})
        return {"doc_id": doc_id, "version": ver, "supersedes": prev["version"] if prev and not late else None, "kind": kind, "matter": d.get("matter"), "duplicate": False, "late": late}

    def list(self, gate: Gate, current_only: bool = True) -> list[dict]:
        w, a = gate.sql()
        rows = self.db.all(f"SELECT doc_id,version,org,matter_id,visibility,kind,status,supersedes,seq,delivered_at FROM documents WHERE {w % 'visibility'} ORDER BY seq", a)
        return [r for r in rows if r["status"] == "current" or not current_only]

    def read(self, gate: Gate, doc_id: str, version: str | None = None) -> dict | None:
        r = (self.db.one("SELECT * FROM documents WHERE doc_id=? AND version=?", (doc_id, version)) if version else
             self.db.one("SELECT * FROM documents WHERE doc_id=? ORDER BY status='current' DESC, seq DESC", (doc_id,)))
        if not r or not gate.allows(f"document:{doc_id}:{r['version']}", r["org"], r["matter_id"], r["visibility"]):
            return None  # "missing" and "forbidden" look the same to the caller
        r["authority"] = facts.authority(r["kind"])
        return r

    def search(self, gate: Gate, query: str, k: int = 8) -> list[dict]:
        from .investigation.index import terms
        t = terms(query)
        if not t:  # only common words, such as "matter summary": nothing to rank by, so offer what may be read, newest first
            return [{"doc_id": d["doc_id"], "version": d["version"]} for d in self.list(gate)][::-1][:k]
        hits = self.db.all("SELECT doc_id,version FROM documents_fts WHERE documents_fts MATCH ? ORDER BY bm25(documents_fts) LIMIT 40", (" OR ".join(f'"{x}"' for x in t),))
        visible = {(d["doc_id"], d["version"]) for d in self.list(gate)}
        return [h for h in hits if (h["doc_id"], h["version"]) in visible][:k]


class ArtifactStore:
    """Versioned outputs. Visibility is inherited from sources and can only become more restrictive."""

    def __init__(self, db: Database):
        self.db = db

    def save(self, gate: Gate, kind: str, matter: str, content: dict, depends_on: list[str], source_visibilities: list[str], at: str | None = None) -> dict:
        prev = self.db.one("SELECT MAX(version) v FROM artifacts WHERE kind=? AND matter_id=?", (kind, matter))["v"] or 0
        vis = combine("team_internal", *source_visibilities)
        aid = new_id("ART")
        with self.db.tx():
            self.db.run("UPDATE artifacts SET status='superseded' WHERE kind=? AND matter_id=? AND status IN ('current','stale')", (kind, matter))
            self.db.insert("artifacts", {"id": aid, "org": gate.actor.org, "matter_id": matter, "visibility": vis, "kind": kind, "version": prev + 1,
                                         "content_json": content, "depends_on": json.dumps(depends_on), "created_at": at or now()})
        return {"artifact_id": aid, "kind": kind, "version": prev + 1, "visibility": vis}

    def latest(self, gate: Gate, kind: str, matter: str) -> dict | None:
        r = self.db.one("SELECT * FROM artifacts WHERE kind=? AND matter_id=? ORDER BY version DESC", (kind, matter))
        if not r or not gate.allows(f"artifact:{r['id']}", r["org"], r["matter_id"], r["visibility"]):
            return None
        r["content"] = json.loads(r["content_json"])
        return r

    def list(self, gate: Gate) -> list[dict]:
        w, a = gate.sql()
        return self.db.all(f"SELECT id,matter_id,visibility,kind,version,depends_on,status,created_at FROM artifacts WHERE {w % 'visibility'} ORDER BY created_at", a)

    def mark_stale(self, doc_id: str, old_version: str) -> list[str]:
        ref = f"{doc_id}:{old_version}"
        ids = [r["id"] for r in self.db.all("SELECT id,depends_on FROM artifacts WHERE status='current'") if ref in json.loads(r["depends_on"] or "[]")]
        for i in ids:
            self.db.run("UPDATE artifacts SET status='stale' WHERE id=?", (i,))
        return ids
