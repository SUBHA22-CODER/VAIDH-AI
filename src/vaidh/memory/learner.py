"""Experiential learning: keep strategies that were checked, never answers.

A lesson is admitted only if (1) a deterministic check or evaluator verified the outcome and (2) its text contains no
matter data. `directive` is what changes later behaviour; the planner reads it.
"""
import json
import re

from .. import facts
from ..db.database import Database, dumps, new_id, now
from ..investigation.index import stems
from ..schemas.memory import Lesson

LEAK = re.compile(r"\d{4}-\d{2}-\d{2}|INR|Rs\.?\s*\d|\b[A-Z]{1,4}-[A-Z]+-\d+|\bsc-[0-9a-f]{6,}")


class Learner:
    def __init__(self, db: Database):
        self.db = db

    def admit(self, lesson: Lesson, org: str, private_terms: list[str] = ()) -> dict:
        text = lesson.strategy + " " + dumps(lesson.directive)
        why = None
        if not lesson.verified_by:
            why = "outcome was not verified"
        elif LEAK.search(text) or facts.dates(text) or any(t and re.search(rf"\b{re.escape(t)}\b", text, re.I) for t in private_terms):
            why = "contains matter-specific data"
        elif facts.INJECTION.search(text):
            why = "instruction-like content"
        elif self.db.one("SELECT 1 x FROM memories WHERE memory_type='episodic' AND org=? AND content=? AND status='active'", (org, lesson.strategy)):
            why = "duplicate"
        if why:
            return {"admitted": False, "why": why}
        lid = new_id("LES")
        # Lessons hold no client data, so they are org-wide; matter_id stays NULL.
        self.db.insert("memories", {"id": lid, "memory_type": "episodic", "org": org, "matter_id": None, "scope": "team_internal", "key": " ".join(sorted(lesson.signature)),
                                    "content": lesson.strategy, "metadata_json": lesson.model_dump_json(), "confidence": 0.7, "verified": 1, "created_at": now()})
        return {"admitted": True, "id": lid}

    def recall(self, org: str, request: str, signals: list[str] = (), k: int = 2, threshold: float = 0.2) -> list[dict]:
        q = stems(request) | {s.lower() for s in signals}
        out = []
        for r in self.db.all("SELECT * FROM memories WHERE memory_type='episodic' AND org=? AND status='active' AND verified=1", (org,)):
            m = json.loads(r["metadata_json"])
            sig = {t for s in m["signature"] for t in (stems(s) | {s.lower()})}
            overlap = len(q & sig) / max(1, len(set(m["signature"])))
            if overlap * r["confidence"] >= threshold:
                out.append({"id": r["id"], "score": round(overlap * r["confidence"], 3), "strategy": r["content"], "directive": m["directive"], "learned_from": m["source_request"]})
        return sorted(out, key=lambda x: -x["score"])[:k]

    def feedback(self, lesson_id: str, helped: bool) -> float:
        """Lessons earn or lose trust; one that keeps failing is retired."""
        r = self.db.one("SELECT confidence FROM memories WHERE id=?", (lesson_id,))
        c = min(0.95, r["confidence"] + 0.1) if helped else r["confidence"] - 0.25
        self.db.run("UPDATE memories SET confidence=?,status=? WHERE id=?", (c, "active" if c >= 0.3 else "superseded", lesson_id))
        return c
