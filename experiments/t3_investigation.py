"""Task 3. Four investigation strategies on R01 and R02, with claim adjudication, both retrieval profiles, the gate ablation and a reduced budget.

Hypotheses: (1) searching for the contrary position raises adverse-finding coverage; (2) one retrieval is cheapest but misses qualifications;
(3) without the groundedness gate, more unsupported claims are accepted; (4) a small budget keeps most of the evidence.
Labels: src/vaidh/evaluation/cases/research_labels.json, written by hand from the judgments before the runs.
Usage: t3_investigation.py [main|profile|ablation|budget]
"""
import asyncio
import json
import sys
import time

from lib import ROOT, S, Group, llm
from vaidh.db.database import Database
from vaidh.evaluation.metrics import claim_metrics, ratio
from vaidh.evaluation.runner import CASES, claims, with_text
from vaidh.investigation.index import ResearchIndex
from vaidh.investigation.pipeline import Investigator
from vaidh.investigation.verifier import verify
from vaidh.memory.store import MemoryStore
from vaidh.policy import Gate
from vaidh.schemas.core import Actor, Tier
from vaidh.schemas.evidence import Claim, EvidenceSpan
from vaidh.prompts import DEFAULTS
from vaidh.toolset import build_tools
from vaidh.workflows.approvals import ActionService
from vaidh.workflows.tools import Tracer
from vaidh.workspace import DocumentStore

LAB = json.loads((CASES / "research_labels.json").read_text(encoding="utf-8"))
Q = {}
for line in (S.data / "research/questions.jsonl").read_text(encoding="utf-8").splitlines():
    if line.strip():
        q = json.loads(line)
        Q[q.get("question_id") or q.get("id")] = q
IX = ResearchIndex()


def covered(findings: list[dict], spans: list[dict]) -> list[bool]:
    have = {(s["document_id"], x["sentence_id"]) for s in spans for x in IX.sentences(s["document_id"]) if min(s["end"], x["end"]) - max(s["start"], x["start"]) >= 0.5 * (x["end"] - x["start"])}
    return [any(tuple(k) in have for k in f["any_of"]) for f in findings]


async def one(g: Group, rid: str, approach: str, *, strategy: str, profile="metadata", gate=True, budget: int | None = None, passages: int = 9, changed="investigation strategy"):
    db = Database(":memory:")
    a = Actor(actor_id="arjun", org="O1", allowed_matters=["A"])
    tr, client = Tracer(db, f"{rid}-{approach}"), llm(budget)
    tools = build_tools(db, Gate(db, a), tr, S, IX, DocumentStore(db), MemoryStore(db), ActionService(db))
    inv = Investigator(IX, client, tools, tr, strategy=strategy, profile=profile, gate_enabled=gate, max_passages=passages)
    t = time.perf_counter()
    r = await inv.run(Q[rid]["question"], Q[rid].get("seed_document_ids"))
    sec = time.perf_counter() - t
    u = client.usage.model_copy()
    u.tool_calls = tools.calls
    judge = llm()  # adjudication cost is separate from the investigation's own cost
    inv.llm = judge
    judged = [(await inv.judge(c["claim"])) | {"label": c["label"]} for c in LAB["claims"][rid]]
    pool = covered(LAB[rid], r["evidence_pool"])
    used = covered(LAB[rid], [e for c in r["claims"] for e in c["evidence"]])
    adv = [i for i, f in enumerate(LAB[rid]) if f["adverse"]]
    need = {d for f in LAB[rid] for d, _ in f["any_of"]}
    docs = {s["document_id"] for s in r["evidence_pool"]}
    pub = r["claims"]
    ms = [ratio("issue_coverage", sum(used), len(used)), ratio("evidence_coverage", sum(pool), len(pool)), ratio("adverse_evidence_coverage", sum(pool[i] for i in adv), len(adv)), ratio("source_selection_recall", len(docs & need), len(need)),
          ratio("source_selection_precision", len(docs & need), len(docs)), ratio("verified_share_of_published", sum(c["status"] == "verified" for c in pub), len(pub)), {"name": "published_claims", "value": len(pub), "numerator": len(pub), "denominator": None},
          *claim_metrics(judged), {"name": "latency_seconds", "value": round(sec, 1), "numerator": None, "denominator": None}]
    g.save(approach, rid, ms, {"result": r, "judged": judged, "judge_usage": judge.usage.model_dump(), "covered_in_pool": pool, "covered_in_claims": used, "trace": db.all("SELECT agent_name,action,input_json,output_json,status,latency_ms,started_at FROM traces ORDER BY id"), "llm_log": client.log},
           u.model_dump(), sec, changed=changed, budget=f"{budget} model calls, {passages} passages" if budget else f"no call limit, {passages} passages")


async def gate_ablation():
    """Same model, same prompt, same claims and evidence; only the deterministic gate is removed."""
    g = Group("ablation_groundedness_gate", "Q10")
    for split in ("final_a", "final_b", "held_out"):
        items = with_text(claims(split), IX)
        for on in (True, False):
            for tier in (Tier.REASONING, Tier.FAST):
                client, t, rows = llm(), time.perf_counter(), []
                for c in items:
                    ev = [EvidenceSpan(ref=f"E{i + 1}", document_id=e["document_id"], source_version="clean_v1", start=e["start"], end=e["end"], quote=e["text"], title=e["title"], role=e["role"]) for i, e in enumerate(c["evidence"])]
                    r = await verify(client, DEFAULTS["claim_verifier"], IX, Claim(text=c["claim"], evidence=ev), tier, on)
                    rows.append({"id": c["id"], "claim": c["claim"], "category": c["category"], "label": c["label"], "status": r.status.value, "checks": r.checks, "decision": "accept" if r.status.value == "verified" else "uncertain" if r.status.value in ("hedged", "human_review") else "reject"})
                g.save(f"gate_{'on' if on else 'off'}_{'4b' if tier == Tier.REASONING else '1.7b'}", split, claim_metrics(rows), {"rows": rows, "llm_log": client.log}, client.usage.model_dump(), time.perf_counter() - t, changed="groundedness gate", budget="1 call per claim")


async def main(what: str):
    if what == "ablation":
        await gate_ablation()
    elif what == "profile":
        g = Group("t3_retrieval_profile", "Q6")
        for rid in ("R01", "R02"):
            await one(g, rid, "adversarial_plain", strategy="adversarial", profile="plain", changed="retrieval profile")
    elif what == "budget":
        g = Group("reduced_budget", "Q6")
        for rid in ("R01", "R02"):
            await one(g, rid, "adversarial_reduced", strategy="adversarial", budget=5, passages=5, changed="budget: 5 model calls and 5 passages per analysis")
    else:
        g = Group("t3_investigation", "Q5")
        for rid in ("R01", "R02"):
            for s in ("single_pass", "iterative", "citation_graph", "adversarial"):
                await one(g, rid, s, strategy=s)


asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "main"))
_ = ROOT
