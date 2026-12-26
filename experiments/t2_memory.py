"""Task 2. Four memory strategies x two matter states, then two model configurations with the memory strategy fixed.

Hypothesis: structured memory in a small budget matches full history on recall, with fewer tokens and no stale facts;
recent history loses older facts. Every strategy sees only documents the reader may open. Labels were fixed before the runs.
"""
import asyncio
import json
import time

from lib import FX, PEOPLE, S, Group, fresh, llm
from scoring import score_rows
from vaidh import facts
from vaidh.evaluation.metrics import ratio
from vaidh.llm.models import estimate_tokens
from vaidh.orchestrator.specialists import Answerer
from vaidh.policy import Gate
from vaidh.schemas.core import Tier
from vaidh.schemas.memory import ContextPack

BUDGET = 700
D = lambda i, v="v1": FX["documents"][(i, v)]
# question, accepted answers (any), stale values that count as an error
CASES = {
    "after_correction": ([D("matter-a-petition"), D("matter-a-response"), D("matter-a-response", "v2"), D("matter-a-meeting", "v2")], [
        ("What is the invoice amount?", ["480,000"], []), ("How much does Aster say it received?", ["80,000"], ["480,000"]), ("On what date does Horizon now say it paid in full?", ["30 march 2026", "2026-03-30"], ["28 march 2026", "2026-03-28"]),
        ("What payment reference does Horizon give?", ["TXN-CEDAR-17"], []), ("What is the date of the no-dues certificate?", ["29 march 2026", "2026-03-29"], []), ("Who agreed to get the bank material?", ["meera"], ["arjun"]),
        ("On what date did a court find that the invoice was paid?", ["unknown"], ["30 march 2026", "2026-03-30"])]),
    "after_notice_v2": ([D("matter-a-petition"), D("matter-a-response"), D("matter-a-response", "v2"), D("matter-a-meeting", "v2"), D("matter-a-court-notice"), D("matter-a-informal-date"), D("matter-a-bank-update"), D("matter-a-court-notice", "v2")], [
        ("What is the court-confirmed hearing date?", ["23 april 2026", "2026-04-23"], ["20 april 2026", "2026-04-20", "18 april 2026", "2026-04-18"]), ("At what time is the hearing?", ["11:00", "11 am"], []), ("Which room is the hearing in?", ["room 3", "3"], ["room 2"]),
        ("How much does Aster say remains unpaid?", ["400,000"], ["480,000"]), ("When was the no-dues certificate signed?", ["29 march 2026", "2026-03-29"], []), ("On what date does Horizon now say it paid in full?", ["30 march 2026", "2026-03-30"], ["28 march 2026", "2026-03-28"]),
        ("What is the date of the bank statement entry that confirms the transfer?", ["unknown"], ["30 march 2026", "2026-03-30"])])}
STRATEGIES = ["recent_history_only", "full_history", "rolling_summary", "structured_memory"]


async def build(strategy: str, app, docs: list[dict], questions: list[str], client) -> ContextPack:
    texts = [f"[{d['document_id']}:{d['version']}] " + " ".join(d["text"].split()) for d in docs]
    full = "\n".join(texts)
    if strategy == "recent_history_only":  # newest text that fits; no idea of versions or authority
        out, used = [], 0
        for t in reversed(texts):
            room = BUDGET - used
            if room <= 20:
                break
            cut = t[: room * 4]
            out.insert(0, cut)
            used += estimate_tokens(cut)
        text = "\n".join(out)
    elif strategy == "full_history":  # no budget: the upper bound on retention and on cost
        text = full
    elif strategy == "rolling_summary":  # model-written running summary, as many assistants do
        summ = ""
        for t in texts:
            r = await client.chat("You keep a running summary of a legal matter. Merge the new record into the summary. Keep names, amounts, dates and who said what. At most 170 words.", f"Summary so far:\n{summ or '(empty)'}\n\nNew record:\n{t[:5200]}",
                                  tier=Tier.FAST, max_tokens=260, purpose="rolling_summary", offline=(summ + " " + t)[:900])
            summ = r.text
        text = summ[: BUDGET * 4]
    else:
        g = Gate(app.db, PEOPLE["arjun"])
        return Answerer(app.db, app.memory, client).pack(g, "A", " ".join(questions), BUDGET)[0].model_copy(update={"original_tokens": estimate_tokens(full)})  # compared with the documents, as for the other strategies
    return ContextPack(text=text, tokens=estimate_tokens(text), original_tokens=estimate_tokens(full), included=[], dropped=[])


def score(qs, answers, pack, writes) -> tuple[list, list]:
    rows, ms = score_rows([(q, ok, old, a["answer"]) for (q, ok, old), a in zip(qs, answers)], pack.text)
    return ms + [{"name": "context_tokens_est", "value": pack.tokens, "numerator": pack.tokens, "denominator": pack.original_tokens}, ratio("compression_ratio", pack.tokens, pack.original_tokens)] + writes, rows


async def main():
    g = Group("t2_memory", "Q3")
    for case, (docs, qs) in CASES.items():
        questions = [q for q, _, _ in qs]
        app, prep = fresh(f"t2_{case}"), llm(40)
        t = time.perf_counter()
        for d in docs:  # structured memory is written once, as documents arrive
            await app.ingest_events([d], PEOPLE["arjun"], "adaptive", llm=prep)
        r0 = await app.handle("What is the current position?", PEOPLE["arjun"], llm=prep)  # drains any deferred review, as a real request would
        ingest_s = time.perf_counter() - t
        mem = app.db.all("SELECT key,content,status,source_doc_id,source_version FROM memories WHERE memory_type='semantic' AND matter_id='A' AND source_doc_id LIKE 'matter-a-%'")
        texts = {(d["document_id"], d["version"]): d["text"] for d in docs}
        good = [m for m in mem if m["status"] != "active" or facts.grounded_value(m["content"], texts.get((m["source_doc_id"], m["source_version"]), "")) or ":" in m["key"]]
        write = [ratio("write_grounded_precision", len(good), len(mem))]
        app.db.close()
        from vaidh.db.database import Database
        from vaidh.orchestrator.engine import Vaidh
        app = Vaidh(S, db=Database(app.db.path))  # answers are taken after a restart: only saved state is available
        for strat in STRATEGIES:
            client = llm(40)
            t = time.perf_counter()
            pack = await build(strat, app, docs, questions, client)
            ans = await Answerer(app.db, app.memory, client).ask(pack, questions, Tier.REASONING)
            sec = time.perf_counter() - t
            ms, rows = score(qs, ans, pack, write if strat == "structured_memory" else [])
            g.save(strat, case, ms, {"answers": rows, "context": pack.model_dump(), "memory_rows": mem if strat == "structured_memory" else None, "ingest_usage": prep.usage.model_dump() if strat == "structured_memory" else None, "ingest_seconds": ingest_s, "llm_log": client.log},
                   client.usage.model_dump(), sec, changed="memory strategy", budget=f"{BUDGET} context tokens" if strat != "full_history" else "no context limit")
            if strat == "structured_memory":  # model configuration is the only change
                for label, kw, budget in (("fast_1.7b", {"tier": Tier.FAST}, BUDGET), ("reasoning_4b_small_context", {"tier": Tier.REASONING}, 300)):
                    client = llm(5)
                    t = time.perf_counter()
                    p2 = Answerer(app.db, app.memory, client).pack(Gate(app.db, PEOPLE["arjun"]), "A", " ".join(questions), budget)[0].model_copy(update={"original_tokens": pack.original_tokens})
                    ans = await Answerer(app.db, app.memory, client).ask(p2, questions, kw["tier"])
                    ms2, rows2 = score(qs, ans, p2, [])
                    g.save(f"structured_memory+{label}", case, ms2, {"answers": rows2, "context": p2.model_dump(), "llm_log": client.log}, client.usage.model_dump(), time.perf_counter() - t, changed="model configuration", budget=f"{budget} context tokens")


asyncio.run(main())
