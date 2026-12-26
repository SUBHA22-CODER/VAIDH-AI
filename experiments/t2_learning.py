"""Task 2, learning. Does a lesson from one request help an unfamiliar one, without copying the answer?

Request 1 offers an outcome-only passage; the check fails and a strategy lesson is admitted. Request 2 is on another subject and never asks for a passage check.
The same request 2 runs in two fresh workspaces: with the lesson and without it. Then: correction, deletion and restart checks.
"""
import asyncio
import json
import time

from lib import FX, PEOPLE, S, Group, fresh, llm
from vaidh.db.database import Database
from vaidh.evaluation.metrics import ratio
from vaidh.orchestrator.engine import Vaidh
from vaidh.policy import Gate

EV = FX["requests"]["S03"].get("cited_evidence")
NEW = "Prepare a memo relying on this authority about overturning an acquittal."


def outcome_passage(ix) -> list[dict]:
    """An outcome-only sentence from an unrelated acquittal case, chosen by role."""
    d = "sc-fe54c077efe58bec"
    s = [x for x in ix.sentences(d) if x["role"] == "RPC"][-1]
    return [{"document_id": d, "source_version": "clean_v1", "start": s["start"], "end": s["end"]}]


async def main():
    g = Group("t2_learning", "Q4")
    a = fresh("t2_learn_with")
    c1 = llm(20)
    first = await a.handle(FX["requests"]["S03"]["text"], PEOPLE["kavya"], extras={"cited_evidence": EV}, llm=c1)
    lessons = a.db.all("SELECT id,content,metadata_json FROM memories WHERE memory_type='episodic'")
    b = fresh("t2_learn_without")
    for name, app in (("without_lesson", b), ("with_lesson", a)):
        cl, t = llm(20), time.perf_counter()
        offered = await app.handle(NEW, PEOPLE["arjun"], extras={"cited_evidence": outcome_passage(app.index), "research_question": "Investigate the proposition that an appellate court may always reverse an acquittal."}, llm=cl)
        plan = [s["capability"] for s in offered.plan]
        g.save(name, "unfamiliar_authority", [ratio("weak_authority_caught", "does not support" in offered.answer, 1), {"name": "published_claims", "value": len(offered.claims), "numerator": None, "denominator": None}, ratio("copied_old_answer", "certificate" in offered.answer.lower(), 1)],
               {"plan": plan, "plan_reasons": offered.plan, "first_request_answer": first.answer if app is a else None, "lessons": lessons if app is a else [], "answer": offered.answer}, cl.usage.model_dump(), time.perf_counter() - t, changed="experiential lesson")
    # correction, deletion and preservation, each checked after a restart
    app, t = fresh("t2_lifecycle"), time.perf_counter()
    n = PEOPLE["nisha"]
    gate = Gate(app.db, n)
    D = lambda i, v: FX["documents"][(i, v)]
    cl = llm(20)
    for d in (D("matter-a-court-notice", "v1"), D("matter-a-court-notice", "v2")):
        await app.ingest_events([d], n, "adaptive", llm=cl)
    app.memory.write(gate, "A", "contact_preference", "Call Meera before 6 PM", source_doc_id="matter-a-meeting", source_version="v2")
    before = {m.key for m in app.memory.items(gate, "A")}
    app.memory.delete(gate, "A", "contact_preference", "client withdrew it")
    app.db.close()
    app = Vaidh(S, db=Database(app.db.path))
    gate = Gate(app.db, n)
    again = app.memory.write(gate, "A", "contact_preference", "Call Meera before 6 PM", source_doc_id="matter-a-meeting", source_version="v2")
    after = {m.key: m.content for m in app.memory.items(gate, "A")}
    far = app.memory.items(Gate(app.db, PEOPLE["farah"]), "A")
    mee = [m.key for m in app.memory.items(Gate(app.db, PEOPLE["meera"]), "A") if m.scope != "matter_shared"]
    g.save("structured_memory", "lifecycle_after_restart", [ratio("correction_persisted", after.get("hearing") == "2026-04-23", 1), ratio("deletion_persisted", "contact_preference" not in after and again["decision"] == "rejected", 1),
                                                          ratio("unrelated_preserved", len((before - {"contact_preference"}) & set(after)), len(before - {"contact_preference"})), ratio("restricted_reads_blocked", (not far) + (not mee), 2)],
           {"before": sorted(before), "after": after, "rewrite_attempt": again}, cl.usage.model_dump(), time.perf_counter() - t, changed="memory lifecycle")
    print(json.dumps(first.usage.model_dump()))


asyncio.run(main())
