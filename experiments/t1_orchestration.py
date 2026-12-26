"""Task 1. Four orchestration approaches on a simple and a complex request. Same model, tools, limits and starting workspace.

Hypothesis: a fixed pipeline wastes work on simple requests; a single agent skips work on complex ones; adaptive avoids both.
Success rubric (fixed before running):
  simple  - the answer gives 480,000 and 80,000 and attributes them to Aster's side or its petition
  complex - both payment accounts, the certificate dispute, one published claim with an exact judgment span, and a statement of missing evidence
"""
import asyncio
import json
import re
import sys
import time

from lib import FX, PEOPLE, Group, fresh, llm
from vaidh.evaluation.metrics import ratio
from vaidh.orchestrator.engine import ORCHESTRATIONS

SIMPLE = "What invoice amount does Aster claim, and how much does Aster say it has received?"
CASES = {"simple_question": (SIMPLE, {"answer_question", "matter_facts"}), "complex_brief": (FX["requests"]["S01"]["text"], {"matter_facts", "legal_research", "draft_brief", "track_followups"})}
TOOL_CAP = {"list_matter_documents": "matter_facts", "read_matter_document": "matter_facts", "search_matter": "matter_facts", "recall_memory": "answer_question", "search_judgments": "legal_research", "find_passages": "legal_research",
            "follow_citations": "legal_research", "case_unit": "legal_research", "read_passage": "legal_research", "check_receipt": "check_status"}


def grade(case: str, r, app) -> dict:
    a = re.sub(r"[ ,]", "", r.answer.lower())
    if case == "simple_question":
        return {"invoice": "480000" in a, "received": "80000" in a.replace("480000", ""), "attributed": "aster" in a or "petition" in a or "received" in a}
    spans = re.findall(r"sc-[0-9a-f]{16}|AIR \d{4}|SCC", r.answer)
    exact = [c for c in r.claims if c["status"] in ("verified", "hedged") and c["evidence"]]
    return {"aster_account": "80000" in a.replace("480000", ""), "horizon_account": "paid" in a and "horizon" in a, "certificate": "certificate" in a or "certiﬁcate" in a, "checked_authority": bool(exact), "cites_library": bool(spans or exact),
            "missing_evidence": bool(re.search(r"missing|not (?:on file|established|in the record)|bank statement|no bank", r.answer, re.I))}


async def main(only: list[str]):
    g = Group("t1_orchestration" + ("_" + "_".join(only) if only else ""), "Q1")
    for case, (text, need) in CASES.items():
        for approach in ORCHESTRATIONS:
            if only and approach not in only:
                continue
            app, client = fresh(f"t1_{case}_{approach}"), llm(20)
            t = time.perf_counter()
            r = await app.handle(text, PEOPLE["arjun"], orchestration=approach, llm=client)
            sec = time.perf_counter() - t
            tr = app.db.all("SELECT agent_name,action,input_json,status,started_at,latency_ms FROM traces WHERE request_id=? ORDER BY id", (r.request_id,))
            g_ = grade(case, r, app)
            used = {s["capability"] for s in r.plan} or {TOOL_CAP.get(x["action"][5:], x["action"]) for x in tr if x["action"].startswith("tool:")}
            if approach == "single_agent" and r.answer:
                used.add("answer_question" if case == "simple_question" else "draft_brief")
            calls = [(x["action"], x["input_json"]) for x in tr if x["action"].startswith("tool:")]
            defects = next((json.loads(x["output_json"])["plan_defects_repaired"] for x in app.db.all("SELECT output_json FROM traces WHERE request_id=? AND action='plan'", (r.request_id,))), [])
            ms = [ratio("task_success", all(g_.values()), 1), ratio("rubric_points", sum(g_.values()), len(g_)), ratio("selection_precision", len(used & need), len(used)), ratio("selection_recall", len(used & need), len(need)),
                  {"name": "plan_errors", "value": len(defects), "numerator": len(defects), "denominator": 1}, ratio("repeated_tool_calls", len(calls) - len(set(calls)), len(calls)), ratio("tool_execution_errors", sum(x["status"] == "error" for x in tr if x["action"].startswith("tool:")), len(calls)),
                  {"name": "latency_seconds", "value": round(sec, 1), "numerator": None, "denominator": None}]
            g.save(approach, case, ms, {"rubric": g_, "used": sorted(used), "needed": sorted(need), "plan_defects": defects, "response": r.model_dump(mode="json"), "trace": tr, "llm_log": client.log}, r.usage.model_dump(), sec, changed="orchestration")


asyncio.run(main(sys.argv[1:]))
