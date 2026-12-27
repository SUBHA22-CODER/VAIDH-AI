"""Versioned prompts in SQLite, with promotion and rollback."""
import json

from ..db.database import Database, dumps, now
from ..prompts import DEFAULTS


class PromptRegistry:
    def __init__(self, db: Database):
        self.db = db
        for name, text in DEFAULTS.items():
            db.conn.execute("INSERT OR IGNORE INTO prompt_versions(prompt_name,version,content,is_active,origin,metrics_json,created_at) VALUES(?,1,?,1,'default','{}',?)", (name, text, now()))
            cur = self.active(name)
            # A database saved by an older release still has that release's wording. Learned wording and a person's rollback are kept.
            if cur["origin"] == "default" and cur["content"] != text and not db.one("SELECT 1 x FROM prompt_versions WHERE prompt_name=? AND content=?", (name, text)):
                self.activate(name, self.add(name, text, "default"), "newer default wording in this release")

    def active(self, name: str) -> dict:
        return self.db.one("SELECT * FROM prompt_versions WHERE prompt_name=? AND is_active=1", (name,))

    def active_all(self) -> dict[str, str]:
        return {r["prompt_name"]: r["content"] for r in self.db.all("SELECT prompt_name,content FROM prompt_versions WHERE is_active=1")}

    def add(self, name: str, content: str, origin: str, parent: int | None = None, metrics: dict | None = None) -> int:
        v = self.db.one("SELECT MAX(version) v FROM prompt_versions WHERE prompt_name=?", (name,))["v"] + 1
        self.db.insert("prompt_versions", {"prompt_name": name, "version": v, "content": content, "is_active": 0, "parent_version": parent or self.active(name)["version"], "origin": origin,
                                           "metrics_json": dumps(metrics or {}), "created_at": now()})
        return v

    def activate(self, name: str, version: int, why: str) -> None:
        with self.db.tx():
            if not self.db.one("SELECT 1 x FROM prompt_versions WHERE prompt_name=? AND version=?", (name, version)):
                raise ValueError(f"{name} has no version {version}")
            self.db.run("UPDATE prompt_versions SET is_active=(version=?) WHERE prompt_name=?", (version, name))
            self.db.audit("system", "prompt_activated", {"prompt": name, "version": version, "why": why})

    def rollback(self, name: str) -> int:
        cur = self.active(name)
        if not cur["parent_version"]:
            return cur["version"]
        self.activate(name, cur["parent_version"], f"rollback from {cur['version']}")
        return cur["parent_version"]

    def history(self, name: str | None = None) -> list[dict]:
        rows = self.db.all("SELECT * FROM prompt_versions" + (" WHERE prompt_name=?" if name else "") + " ORDER BY prompt_name,version", (name,) if name else ())
        return [r | {"metrics": json.loads(r.pop("metrics_json") or "{}")} for r in rows]
