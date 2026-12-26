import asyncio

import pytest

from vaidh.orchestrator.estimator import estimate
from vaidh.orchestrator.router import MODEL_CHOOSABLE, select_route, validate_plan
from vaidh.workflows.tools import ToolBudgetExceeded, ToolRegistry, ToolUnavailable, Tracer, TransientToolError

SIMPLE = "What is the confirmed hearing date?"
COMPLEX = "Investigate whether a certificate always bars a claim, compare judgments on both sides and prepare a brief with missing evidence and next steps."


def plan(text):
    e = estimate(text)
    return e, validate_plan([{"capability": c, "depends_on": []} for c in e["capabilities"]])[0]


def test_simple_and_complex_requests_route_differently():
    (e1, p1), (e2, p2) = plan(SIMPLE), plan(COMPLEX)
    r1, r2 = select_route(e1, p1, ""), select_route(e2, p2, "")
    assert (r1.complexity.value, r2.complexity.value) == ("SIMPLE", "COMPLEX")
    assert r1.tier.value == "FAST_LOCAL" and r2.tier.value == "REASONING"
    assert r2.mode.value == "PARALLEL" and r1.mode.value != "PARALLEL"
    assert "search_judgments" in r2.tools and "search_judgments" not in r1.tools


def test_plan_repair_adds_prerequisites_and_breaks_cycles():
    steps, defects = validate_plan([{"capability": "draft_brief", "depends_on": ["track_followups"]}, {"capability": "track_followups", "depends_on": ["draft_brief"]}, {"capability": "teleport"}])
    order = [s.id for s in steps]
    assert order.index("matter_facts") < order.index("draft_brief") and "teleport" not in order
    assert any("prerequisite" in d for d in defects) and any("cycle" in d for d in defects) and any("unknown" in d for d in defects)


def test_the_model_cannot_plan_a_write():
    assert "execute_action" not in MODEL_CHOOSABLE and "record_approval" not in MODEL_CHOOSABLE


def _registry(db, handler, **kw):
    from pydantic import BaseModel

    class A(BaseModel):
        x: int = 1
    r = ToolRegistry(Tracer(db, "R"), **kw)
    r.add("t", "d", A, handler)
    r.add("w", "d", A, handler, writes=True)
    return r


async def test_transient_tool_failure_is_retried(db):
    n = []

    def flaky(a):
        n.append(1)
        if len(n) < 3:
            raise TransientToolError("busy")
        return "ok"
    assert await _registry(db, flaky).call("t") == "ok" and len(n) == 3
    assert [r["status"] for r in db.all("SELECT status FROM traces ORDER BY id")] == ["retry", "retry", "ok"]


async def test_writes_are_never_retried(db):
    n = []

    def bad(a):
        n.append(1)
        raise TransientToolError("busy")
    with pytest.raises(ToolUnavailable):
        await _registry(db, bad).call("w")
    assert len(n) == 1


async def test_tool_timeout_then_circuit_opens(db):
    async def slow(a):
        await asyncio.sleep(1)
    r = _registry(db, slow, timeout_s=0.01, retries=0)
    for _ in range(3):
        with pytest.raises(ToolUnavailable):
            await r.call("t")
    assert "t" not in r.available() and db.all("SELECT status FROM traces")[-1]["status"] == "skipped"


async def test_tool_budget(db):
    r = _registry(db, lambda a: 1, max_calls=1)
    await r.call("t")
    with pytest.raises(ToolBudgetExceeded):
        await r.call("t")


async def test_independent_steps_overlap_in_time(app, people):
    r = await app.handle(COMPLEX, people["arjun"])
    t = {x["action"]: (x["started_at"], x["started_at"] + x["latency_ms"] / 1000) for x in app.db.all("SELECT * FROM traces WHERE request_id=? AND action LIKE 'step:%'", (r.request_id,))}
    a, b = t["step:matter_facts"], t["step:legal_research"]
    assert a[0] < b[1] and b[0] < a[1]
    assert t["step:draft_brief"][0] >= max(a[1], b[1]) - 0.01


@pytest.mark.parametrize("mode", ["single_agent", "fixed_sequential", "fixed_parallel", "adaptive"])
async def test_every_orchestration_runs_and_is_traced(app, people, mode):
    r = await app.handle(SIMPLE, people["arjun"], orchestration=mode)
    assert r.answer and app.db.one("SELECT COUNT(*) n FROM traces WHERE request_id=?", (r.request_id,))["n"] > 0
