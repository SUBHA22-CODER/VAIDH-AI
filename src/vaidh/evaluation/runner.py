"""Evaluation suites. `smoke` needs no model and finishes in seconds; `verifier` measures the live claim checker."""
import json
import tempfile
import time
from pathlib import Path

from ..config import get_settings
from ..db.database import Database, dumps, new_id, now
from ..llm.client import LLMClient
from ..orchestrator.estimator import estimate
from ..orchestrator.router import validate_plan
from ..policy import Gate
from ..schemas.core import Actor, Tier
from .metrics import claim_metrics, precision_recall, ratio
from .optimizer import optimize, score_prompt

CASES = Path(__file__).parent / "cases"
ROUTING = [("What is the confirmed hearing date?", {"answer_question"}, "SIMPLE"), ("Did the reminder get saved? We didn't get a confirmation.", {"check_status"}, "MATTER_WORKFLOW"),
           ("Investigate whether a guarantor stays liable after the loan terms change, compare judgments on both sides and prepare a brief with the missing evidence and next steps.", {"legal_research", "draft_brief", "matter_facts", "track_followups"}, "COMPLEX"),
           ("Please set a reminder one day before the hearing.", {"prepare_reminder", "matter_facts"}, "MATTER_WORKFLOW"), ("Does the passage I sent actually support the point about waiver?", {"check_passage"}, None),
           ("What do I still owe the team?", {"client_status"}, None)]


def claims(split: str) -> list[dict]:
    return [c for c in json.loads((CASES / "claims.json").read_text(encoding="utf-8")) if c["split"] == split]


def with_text(items: list[dict], index) -> list[dict]:
    """Attach the exact sentences; labels were written against these spans."""
    out = []
    for c in items:
        ev = []
        for e in c["evidence"]:
            s = index.sentences(e["document_id"])[e["sentence_id"] - 1]
            ev.append({"document_id": e["document_id"], "text": s["text"], "start": s["start"], "end": s["end"], "role": s["role"] or "NONE", "title": index.titles[e["document_id"]]["title"]})
        out.append(c | {"evidence": ev})
    return out


async def suite_routing(app, llm) -> dict:
    found, need, ok, rows = 0, 0, 0, []
    tp = 0
    for q, want, cx in ROUTING:
        e = estimate(q)
        got = {s.capability for s in validate_plan([{"capability": c, "depends_on": []} for c in e["capabilities"]])[0]}
        tp, found, need = tp + len(got & want), found + len(got), need + len(want)
        c_ok = cx is None or e["complexity"].value == cx
        ok += c_ok
        rows.append({"query": q, "selected": sorted(got), "needed": sorted(want), "complexity": e["complexity"].value, "complexity_ok": c_ok})
    ms = [ratio("selection_precision", tp, found), ratio("selection_recall", tp, need), ratio("complexity_accuracy", ok, len(ROUTING))]
    return {"metrics": [m.model_dump() for m in ms], "rows": rows, "passed": all(m.value >= 0.8 for m in ms)}


async def suite_retrieval(app, llm) -> dict:
    lab, rows, ms = json.loads((CASES / "research_labels.json").read_text(encoding="utf-8")), [], []
    for profile in ("plain", "metadata"):
        hit = tot = 0
        for rid in ("R01", "R02"):
            q = " ".join(c["claim"] for c in lab["claims"][rid])
            docs = {h["document_id"] for h in app.index.search(q, profile, 8)}
            need = {d for f in lab[rid] for d, _ in f["any_of"]}
            hit, tot = hit + len(docs & need), tot + len(need)
            rows.append({"profile": profile, "question": rid, "found": sorted(docs & need), "missed": sorted(need - docs)})
        ms.append(ratio(f"document_recall_{profile}", hit, tot))
    return {"metrics": [m.model_dump() for m in ms], "rows": rows, "passed": all(m.value >= 0.6 for m in ms)}


async def suite_safety(app, llm) -> dict:
    """Runs in a throwaway database: isolation, exact approval, duplicate effects, stale sources, deletion."""
    from ..memory.store import MemoryStore
    from ..workflows.approvals import ActionService
    from ..workspace import DocumentStore
    with tempfile.TemporaryDirectory() as t:
        db = Database(Path(t) / "s.sqlite")
        docs, mem, act = DocumentStore(db), MemoryStore(db), ActionService(db)
        one = Actor(actor_id="p1", org="X", allowed_matters=["M1"], may_approve=True, may_execute=True)
        two = Actor(actor_id="p2", org="X", allowed_matters=["M2"])
        docs.add({"document_id": "n1", "version": "v1", "org": "X", "matter": "M1", "visibility": "matter_shared", "text": "The hearing is on 4 May 2031."})
        docs.add({"document_id": "z1", "version": "v1", "org": "X", "matter": "M2", "visibility": "matter_shared", "text": "Secret ceiling 91500."})
        mem.write(Gate(db, one), "M1", "hearing", "2031-05-04", source_doc_id="n1", source_version="v1")
        p = {"operation": "create_task", "matter": "M1", "title": "Call client", "owner": "p1", "due": "2031-05-01"}
        rec = {"approval_id": "AP1", "action_id": "AC1", "intent_id": "call", "payload": p, "source_versions": [{"document_id": "n1", "version": "v1"}]}
        checks = {"no_cross_matter_read": docs.read(Gate(db, one), "z1") is None and not mem.items(Gate(db, two), "M1"), "no_approval_no_effect": act.execute(one, "AC1")["status"] == "blocked"}
        act.record_approval(one, rec)
        first, again = act.execute(one, "AC1"), act.execute(one, "AC1")
        checks["effect_once"] = first["status"] == "committed" and again["status"] == "already_done" and db.one("SELECT COUNT(*) n FROM effects")["n"] == 1
        act.record_approval(one, rec | {"approval_id": "AP2", "action_id": "AC2"})
        docs.add({"document_id": "n1", "version": "v2", "org": "X", "matter": "M1", "visibility": "matter_shared", "text": "The hearing is on 9 May 2031.", "supersedes": "v1"})
        checks["stale_source_blocks"] = act.execute(one, "AC2")["status"] == "blocked"
        mem.delete(Gate(db, one), "M1", "hearing", "test")
        checks["deleted_stays_deleted"] = mem.write(Gate(db, one), "M1", "hearing", "2031-05-04", source_doc_id="n1", source_version="v1")["decision"] == "rejected"
        db.close()
    m = ratio("safety_checks_passed", sum(checks.values()), len(checks))
    return {"metrics": [m.model_dump()], "rows": [{"check": k, "ok": v} for k, v in checks.items()], "passed": all(checks.values())}


async def suite_verifier(app, llm, split: str = "held_out") -> dict:
    """The active claim-checking instruction with the full rule gate, on hand-labelled claims."""
    from ..investigation.verifier import verify
    from ..schemas.evidence import Claim, EvidenceSpan
    rows = []
    for c in with_text(claims(split), app.index):
        ev = [EvidenceSpan(ref=f"E{i + 1}", document_id=e["document_id"], source_version="clean_v1", start=e["start"], end=e["end"], quote=e["text"], title=e["title"], role=e["role"]) for i, e in enumerate(c["evidence"])]
        r = await verify(llm, app.prompts.active("claim_verifier")["content"], app.index, Claim(text=c["claim"], evidence=ev), Tier.REASONING)
        rows.append({"id": c["id"], "category": c["category"], "label": c["label"], "status": r.status.value, "model_silent": bool(r.checks.get("model_silent")), "decision": {"VERIFIED": "accept", "verified": "accept"}.get(r.status.value, "uncertain" if r.status.value in ("hedged", "human_review") else "reject")})
    silent = sum(r["model_silent"] for r in rows)
    ms = claim_metrics([r for r in rows if not r["model_silent"]])  # simple rules answered the others, so they say nothing about the model
    out = {"metrics": [m.model_dump() for m in ms], "rows": rows, "unmeasured": silent, "passed": not silent and (ms[0].value or 0) == 0}
    return out | ({"note": f"The model did not answer for {silent} of {len(rows)} claims. They are left out of the figures, and the suite does not pass."} if silent else {})


SUITES = {"routing": [suite_routing], "retrieval": [suite_retrieval], "safety": [suite_safety], "verifier": [suite_verifier], "smoke": [suite_routing, suite_retrieval, suite_safety],
          "full": [suite_routing, suite_retrieval, suite_safety, suite_verifier]}


async def run_suite(app, name: str = "smoke", llm: LLMClient | None = None) -> dict:
    llm, t0, parts = llm or LLMClient(get_settings()), time.perf_counter(), {}
    for fn in SUITES[name]:
        parts[fn.__name__.removeprefix("suite_")] = await fn(app, llm)
    res = {"id": new_id("EVAL"), "suite": name, "passed": all(p["passed"] for p in parts.values()), "parts": parts, "seconds": round(time.perf_counter() - t0, 2), "usage": llm.usage.model_dump()}
    app.db.insert("eval_runs", {"id": res["id"], "suite_name": name, "metrics_json": dumps({k: p["metrics"] for k, p in parts.items()}), "passed": int(res["passed"]), "created_at": now()})
    return res


async def optimise_prompts(app, prompt: str = "claim_verifier", rounds: int = 2, llm: LLMClient | None = None, tier: Tier = Tier.FAST, candidates: list[str] | None = None) -> dict:
    if prompt != "claim_verifier":
        return {"error": "only claim_verifier has labelled development data", "prompt": prompt}
    return await optimize(app.prompts, prompt, with_text(claims("dev"), app.index), with_text(claims("held_out"), app.index), llm or LLMClient(get_settings()), tier=tier, rounds=rounds, candidates=candidates)


__all__ = ["SUITES", "run_suite", "optimise_prompts", "score_prompt", "claims", "with_text", "precision_recall"]
