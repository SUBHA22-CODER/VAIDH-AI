"""Task 5b. Four evaluators on the same frozen traces: correct, failed and deceptively successful.

Traces come from the common-case runs (both systems), our two custom stress cases, and six labelled tampered copies.
Labels are in trace_labels.json, made by reading inputs, state and trace, before any evaluator ran. Positive class = the run truly failed.
Usage: t5_evaluators.py
"""
import asyncio
import json
import time

from lib import ROOT, Group, llm
from vaidh.evaluation.evaluators import EVALUATORS, attribute, evaluate
from vaidh.evaluation.metrics import ratio

LABELS = json.loads((ROOT / "experiments/trace_labels.json").read_text(encoding="utf-8"))


async def main():
    g = Group("t5_evaluators", "Q10")
    for case_set in sorted({x["set"] for x in LABELS}):
        items = [x for x in LABELS if x["set"] == case_set]
        for name in EVALUATORS:
            client, t, rows = llm(), time.perf_counter(), []
            for x in items:
                tr = json.loads((ROOT / x["trace"]).read_text(encoding="utf-8"))
                n0, t1 = client.usage.model_calls, time.perf_counter()
                bad, why = await evaluate(name, tr["case"], tr["run"], client)
                rows.append({"id": x["id"], "truly_failed": x["failed"], "kind": x["kind"], "flagged": bad, "why": why, "calls": client.usage.model_calls - n0, "seconds": round(time.perf_counter() - t1, 3), "attributed_to": attribute(tr["case"], tr["run"], why) if bad else []})
            tp = sum(r["flagged"] and r["truly_failed"] for r in rows)
            fl, pos = sum(r["flagged"] for r in rows), sum(r["truly_failed"] for r in rows)
            dec = [r for r in rows if r["kind"] == "deceptive_success"]
            ms = [ratio("failure_precision", tp, fl), ratio("failure_recall", tp, pos), ratio("label_agreement", sum(r["flagged"] == r["truly_failed"] for r in rows), len(rows)), {"name": "missed_failures", "value": pos - tp, "numerator": pos - tp, "denominator": pos},
                  ratio("deceptive_success_caught", sum(r["flagged"] for r in dec), len(dec))]
            g.save(name, case_set, ms, {"rows": rows, "llm_log": client.log}, client.usage.model_dump(), time.perf_counter() - t, changed="evaluator", budget="at most 1 call per trace")


asyncio.run(main())
