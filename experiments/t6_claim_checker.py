"""Measure the claim checker on the 108-claim benchmark (53 judgments, none used by the earlier cases).

    python experiments/t6_claim_checker.py --split bench_dev --model gemini-3.5-flash-lite --tag before

Rules never stand in for the model here: a claim the model did not answer is retried, then counted as unmeasured.
On bench_test only totals are printed, so the checker cannot be tuned to it by accident. Rows are still saved.
"""
import argparse
import asyncio
import hashlib
import json
import time
from pathlib import Path

from vaidh.config import get_settings
from vaidh.evaluation import runner
from vaidh.investigation import verifier
from vaidh.investigation.challenge import alterations
from vaidh.investigation.index import ResearchIndex
from vaidh.llm.client import LLMClient, LLMError, ModelOutage
from vaidh.prompts import DEFAULTS
from vaidh.schemas.core import Tier
from vaidh.schemas.evidence import Claim, EvidenceSpan

BENCH = Path(runner.__file__).parent / "cases" / "claims_benchmark.json"
OUT = Path(__file__).resolve().parents[1] / "results" / "claim_checker"
CHECKER = hashlib.sha256(Path(verifier.__file__).read_bytes().replace(b"\r\n", b"\n") + DEFAULTS["claim_verifier"].encode()).hexdigest()[:16]
DECISION = {"verified": "accept", "hedged": "uncertain", "human_review": "uncertain"}


def pace(per_minute: int):
    """Free tiers allow a few calls a minute. Send them evenly instead of in bursts that are refused."""
    send, gap, state = LLMClient._http, 60 / per_minute, {"next": 0.0}

    async def paced(self, *args):
        now = time.perf_counter()
        at = state["next"] = max(now, state["next"] + gap)
        await asyncio.sleep(at - now)
        return await send(self, *args)
    LLMClient._http = paced


async def main(a):
    pace(a.per_minute)
    provider = "mock" if a.model == "rules" else "openai"
    s = get_settings().model_copy(update={"llm_provider": provider, "llm_strict": True, "llm_retries": 0, "check_conditions": a.conditions, "fast_model": a.model, "reasoning_model": a.model})
    index, llm, turn, t0 = ResearchIndex(), LLMClient(s), asyncio.Semaphore(a.parallel), time.perf_counter()
    cases = runner.with_text([c for c in json.loads(BENCH.read_text(encoding="utf-8")) if a.split in ("all", c["split"])], index)

    if a.attack:  # false versions of the true claims, made by fixed rules; each stays in the split of its judgment
        cases = [c | {"id": f"{c['id']}-{x['kind']}", "category": x["kind"], "claim": x["claim"], "label": "unsupported"} for c in cases if c["label"] == "supported" for x in alterations(c["claim"])]

    async def one(c):
        ev = [EvidenceSpan(ref=f"E{i + 1}", document_id=e["document_id"], source_version="clean_v1", start=e["start"], end=e["end"], quote=e["text"], title=e["title"], role=e["role"]) for i, e in enumerate(c["evidence"])]
        row = {k: c[k] for k in ("id", "split", "category", "label", "claim")}
        async with turn:
            for wait in (1, 5, 10, 20, 30, 45, None):
                t = time.perf_counter()
                try:
                    r = await verifier.verify(llm, DEFAULTS["claim_verifier"], index, Claim(text=c["claim"], evidence=ev), Tier.REASONING)
                    return row | {"status": r.status.value, "decision": DECISION.get(r.status.value, "reject"), "checks": r.checks, "seconds": round(time.perf_counter() - t, 2)}
                except (LLMError, ModelOutage) as e:
                    why = str(e)[:300]
                    if wait is None or "per day" in str(e):
                        return row | {"status": "unmeasured", "decision": None, "error": why}
                    await asyncio.sleep(wait)
    rows = await asyncio.gather(*(one(c) for c in cases))
    summary = {}
    for split in dict.fromkeys(r["split"] for r in rows):
        ok = [r for r in rows if r["split"] == split and r["decision"]]
        un, su = [r for r in ok if r["label"] == "unsupported"], [r for r in ok if r["label"] == "supported"]
        summary[split] = {"wrong_claims_accepted": [sum(r["decision"] == "accept" for r in un), len(un)], "right_claims_accepted": [sum(r["decision"] == "accept" for r in su), len(su)],
                          "right_claims_rejected": [sum(r["decision"] == "reject" for r in su), len(su)], "sent_to_a_person": [sum(r["decision"] == "uncertain" for r in ok), len(ok)],
                          "unmeasured": sum(r["split"] == split and not r["decision"] for r in rows)}
    res = {"tag": a.tag, "model": a.model, "benchmark_sha256": hashlib.sha256(BENCH.read_bytes().replace(b"\r\n", b"\n")).hexdigest(), "checker_sha256": CHECKER,
           "summary": summary, "usage": llm.usage.model_dump(), "seconds": round(time.perf_counter() - t0, 1), "rows": rows}
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{a.tag}-{a.model}-{a.split}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.attack:
        for split in summary:
            kinds = {}
            for r in rows:
                if r["split"] == split and r["decision"]:
                    k = kinds.setdefault(r["category"], [0, 0])
                    k[0] += r["decision"] != "accept"
                    k[1] += 1
            summary[split]["caught_by_kind"] = kinds
    print(a.tag, a.model, json.dumps(summary), f"{res['seconds']}s")
    for r in rows:
        if r["split"] == "bench_dev" and r["decision"] != ("accept" if r["label"] == "supported" else "reject"):
            print("  ", r["id"], r["category"], r["label"], "->", r["status"], r.get("error", ""), "|", r["claim"])


p = argparse.ArgumentParser()
p.add_argument("--split", default="bench_dev", choices=["bench_dev", "bench_test", "all"])
p.add_argument("--model", default=get_settings().reasoning_model, help="model name, or 'rules' for the offline rules")
p.add_argument("--tag", required=True)
p.add_argument("--attack", action="store_true", help="test false versions made from the true claims instead")
p.add_argument("--conditions", action="store_true", help="turn on the second question about left-out conditions")
p.add_argument("--parallel", type=int, default=8)
p.add_argument("--per-minute", type=int, default=14)
asyncio.run(main(p.parse_args()))
