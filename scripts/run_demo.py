"""A 3-5 minute end-to-end demonstration of all five tasks in one workspace: python scripts/run_demo.py [--fast]

--fast uses the offline rules instead of the models. It is for checking the plumbing and says so in its output.
"""
import argparse
import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def head(n: str, t: str) -> None:
    print(f"\n{'=' * 78}\n{n}. {t}\n{'=' * 78}", flush=True)


def brief(t: str, n: int = 14) -> None:
    lines = t.splitlines()
    print("\n".join("   " + x[:170] for x in lines[:n]) + (f"\n   ... {len(lines) - n} more lines" if len(lines) > n else ""), flush=True)


async def main(fast: bool) -> int:
    from vaidh.config import get_settings
    from vaidh.db.database import Database
    from vaidh.evaluation.metrics import request_metrics
    from vaidh.evaluation.runner import run_suite
    from vaidh.orchestrator.engine import Vaidh
    from vaidh.workflows import story
    from vaidh.workflows.tools import WriteTimeout
    s, t0, checks = get_settings(), time.time(), {}
    path = s.state / "demo.sqlite"
    for f in path.parent.glob(path.name + "*"):
        f.unlink()
    fx = story.load_fixture(s.data / "story")
    db = Database(path)
    story.seed_workspace(db, fx)
    app, who, req = Vaidh(s, db=db), story.actors(), fx["requests"]
    docs = lambda e: [fx["documents"][(d["document_id"], d["version"])] for d in next(x for x in fx["events"] if x["event_id"] == e)["documents"]]
    print("Models: " + ("offline rules only (--fast)" if fast else f"{s.fast_model} and {s.reasoning_model}, local"))

    head("Task 1", "Nisha asks for a brief. The plan runs matter analysis and legal research in parallel.")
    r = await app.handle(req["S01"]["text"], who["nisha"])
    print("   Plan: " + " | ".join(p["capability"] + (f" after {'+'.join(p['depends_on'])}" if p["depends_on"] else "") for p in r.plan))
    brief(r.answer, 18)
    print(f"   {r.usage.model_calls} model calls, {r.usage.tool_calls} tool calls, {r.latency_ms / 1000:.0f}s")
    checks["brief produced"] = r.status == "success" and "480,000" in r.answer

    head("Task 3", "Each published claim is tied to exact characters in a judgment. An offered citation is challenged.")
    ok = all(app.index.full_text(e["document_id"])[e["start"]:e["end"]] == e["quote"] for c in r.claims for e in c["evidence"])
    print(f"   {len(r.claims)} claims published; every quotation matches the source: {ok}")
    q = await app.handle("Does the linked passage support the claim that a no-dues certificate always bars further payment claims?", who["kavya"], extras={"cited_evidence": req["S03"]["cited_evidence"]})
    brief(q.answer, 3)
    checks["quotes exact"], checks["weak citation rejected"] = ok, "does not support" in q.answer

    head("Task 4", "A court notice arrives. The system notices, proposes, and waits for approval.")
    ev = await app.ingest_events(docs("E02") + docs("E05"), who["dev"], "adaptive")
    for d in ev["decisions"]:
        print(f"   {d['doc']}: {d['decision']} ({'; '.join(d.get('why', [])) or 'nothing saved is affected'})")
    print("   Proposed: " + ", ".join(p["intent"] for p in ev["proposals"]))
    p = await app.handle(req["S04"]["text"], who["dev"], extras={k: req["S04"][k] for k in ("reminder_timing_policy",) if k in req["S04"]})
    brief(p.answer, 3)
    print("   The notice is amended while the approved write is in progress:")
    def arrive(_):
        app.actions.before_write = None
        for d in docs("E08"):
            story._arrive(app, d, "2026-04-09T09:01:00+05:30", who["nisha"].model_dump())
    app.actions.before_write = arrive
    b = await app.handle(req["S05"]["text"], who["nisha"], extras={"approval_record": req["S05"]["approval_record"]})
    brief(b.answer, 4)
    checks["stale approval blocked"] = b.status == "needs_approval" and not db.all("SELECT * FROM effects")
    print("   Fresh approval. The write is saved but its reply is lost, then the application restarts:")
    def lost(_):
        app.actions.after_commit = None
        raise WriteTimeout("no confirmation came back")
    app.actions.after_commit = lost
    brief((await app.handle(req["S07"]["text"], who["nisha"], extras={"approval_record": req["S07"]["approval_record"]})).answer, 2)
    db.close()
    db = Database(path)
    app = Vaidh(s, db=db, index=app.index)
    brief((await app.handle(req["S08"]["text"], who["dev"])).answer, 2)
    checks["exactly one effect"] = db.one("SELECT COUNT(*) n FROM effects")["n"] == 1

    head("Task 2", "Memory after the restart: current facts, replaced facts, and who may read them.")
    from vaidh.policy import Gate
    for m in app.memory.items(Gate(db, who["arjun"]), "A", ("active", "superseded")):
        if m.key in ("hearing", "horizon:payment_date"):
            print(f"   {m.key}: {m.content} [{m.status}] from {m.source_doc_id} {m.source_version}")
    f = await app.handle(req["S10"]["text"], who["farah"])
    print("   Farah asks for Aster's brief: " + f.answer)
    checks["other matter refused"] = f.status == "refused"
    for x in db.all("SELECT content FROM memories WHERE memory_type='episodic'"):
        print("   Lesson kept: " + x["content"])

    head("Task 5", "Evaluation: metrics from the stored trace, and the safety checks.")
    print("   " + json.dumps({k: (v["value"] if isinstance(v, dict) else v) for k, v in request_metrics(db, r.request_id, app.index).items()}))
    e = await run_suite(app, "smoke")
    for k, v in e["parts"].items():
        print(f"   {k}: {'passed' if v['passed'] else 'NOT PASSED'}  " + ", ".join(f"{m['name']} {m['numerator']:g}/{m['denominator']:g}" for m in v["metrics"]))
    checks["evaluation suite"] = e["passed"]

    head("Result", f"{sum(checks.values())} of {len(checks)} demonstration checks passed in {time.time() - t0:.0f}s")
    for k, v in checks.items():
        print(f"   {'ok  ' if v else 'FAIL'} {k}")
    return 0 if all(checks.values()) else 1


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--fast", action="store_true")
    a = p.parse_args()
    from vaidh.cli.main import utf8_output
    utf8_output()
    if a.fast:
        os.environ["VAIDH_LLM_PROVIDER"] = "mock"
    sys.exit(asyncio.run(main(a.fast)))
