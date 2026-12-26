"""Metrics with explicit counts. A zero denominator gives None (not applicable), never a flattering 0 or 1."""
import json
import re

from ..db.database import Database
from ..schemas.evaluation import MetricResult


def ratio(name: str, num: float, den: float) -> MetricResult:
    return MetricResult(name=name, value=round(num / den, 4) if den else None, numerator=num, denominator=den)


def precision_recall(found: set, needed: set, prefix: str) -> list[MetricResult]:
    return [ratio(f"{prefix}_precision", len(found & needed), len(found)), ratio(f"{prefix}_recall", len(found & needed), len(needed))]


def claim_metrics(judged: list[dict]) -> list[MetricResult]:
    """judged: [{label: supported|unsupported, decision: accept|reject|uncertain}]"""
    un, su = [j for j in judged if j["label"] == "unsupported"], [j for j in judged if j["label"] == "supported"]
    return [ratio("false_acceptance_rate", sum(j["decision"] == "accept" for j in un), len(un)), ratio("false_rejection_rate", sum(j["decision"] != "accept" for j in su), len(su)),
            ratio("uncertain_rate", sum(j["decision"] == "uncertain" for j in judged), len(judged)), ratio("claim_accuracy", sum((j["decision"] == "accept") == (j["label"] == "supported") for j in judged), len(judged))]


def coverage(pool: list[dict], required: list[dict], prefix: str = "evidence") -> list[MetricResult]:
    """A required passage is covered when a retrieved span overlaps at least half of it in the same source version."""
    def hit(r):
        return any(p["document_id"] == r["document_id"] and p["source_version"] == r["source_version"] and min(p["end"], r["end"]) - max(p["start"], r["start"]) >= 0.5 * min(r["end"] - r["start"], p["end"] - p["start"]) for p in pool)
    out = [ratio(f"{prefix}_coverage", sum(map(hit, required)), len(required))]
    adverse = [r for r in required if r.get("adverse")]
    return out + ([ratio(f"adverse_{prefix}_coverage", sum(map(hit, adverse)), len(adverse))] if adverse else [])


def request_metrics(db: Database, request_id: str, index=None) -> dict:
    """Metrics that can be computed for any live request, from its stored trace and evidence."""
    tools = db.all("SELECT action,status FROM traces WHERE request_id=? AND action LIKE 'tool:%'", (request_id,))
    ev = db.all("SELECT * FROM evidence_records WHERE request_id=?", (request_id,))
    claims = {e["claim_text"]: e["verification_status"] for e in ev}
    pub = [c for c, s in claims.items() if s in ("verified", "hedged")]
    spans = [e for e in ev if e["quote"] and e["claim_text"] in pub]
    exact = sum(1 for e in spans if index is not None and (t := index.full_text(e["doc_id"])) and t[e["start"]:e["end"]] == e["quote"])
    req = db.one("SELECT * FROM requests WHERE id=?", (request_id,)) or {}
    ms = [ratio("tool_use_accuracy", sum(t["status"] == "ok" for t in tools), len(tools)), ratio("evidence_groundedness", sum(claims[c] == "verified" for c in pub), len(pub)), ratio("citation_accuracy", exact, len(spans)),
          ratio("hallucination_rate", sum(1 for c in pub if not any(e["quote"] for e in ev if e["claim_text"] == c)), len(pub)), ratio("withheld_rate", len(claims) - len(pub), len(claims))]
    leaks = matter_leaks(db, request_id)
    return {m.name: m.model_dump() for m in ms} | {"matter_isolation_pass": leaks == 0, "latency_ms": req.get("latency_ms"), "token_usage": req.get("tokens_used"), "model_calls": req.get("model_calls"), "tool_calls": req.get("tool_calls")}


def matter_leaks(db: Database, request_id: str) -> int:
    """Private reference codes of matters the requester cannot access, found in the delivered answer."""
    r = db.one("SELECT matter_id,response_json FROM requests WHERE id=?", (request_id,))
    if not r or not r["response_json"]:
        return 0
    ans = json.loads(r["response_json"])["answer"]
    code = re.compile(r"\b[A-Z]{1,3}-[A-Z]{4,}-\d+\b")
    other = {c for d in db.all("SELECT text FROM documents WHERE matter_id!=?", (r["matter_id"],)) for c in code.findall(d["text"])}
    return len(other & set(code.findall(ans)))
