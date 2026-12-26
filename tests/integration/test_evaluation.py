import pytest

from tests.conftest import CUSTOM
from vaidh.evaluation import optimizer
from vaidh.evaluation.evaluators import attribute, outcome_only, state_rules
from vaidh.evaluation.metrics import claim_metrics, coverage, matter_leaks, ratio
from vaidh.evaluation.prompt_registry import PromptRegistry


def test_metrics_have_counts_and_never_hide_a_zero_denominator():
    assert ratio("x", 0, 0).value is None
    m = {x.name: x.value for x in claim_metrics([{"label": "unsupported", "decision": "accept"}, {"label": "unsupported", "decision": "reject"}, {"label": "supported", "decision": "uncertain"}])}
    assert m["false_acceptance_rate"] == 0.5 and m["false_rejection_rate"] == 1.0


def test_coverage_needs_the_same_source_version():
    need = [{"document_id": "d", "source_version": "clean_v1", "start": 0, "end": 100}]
    assert coverage([{"document_id": "d", "source_version": "clean_v1", "start": 10, "end": 90}], need)[0].value == 1
    assert coverage([{"document_id": "d", "source_version": "clean_v2", "start": 10, "end": 90}], need)[0].value == 0


def fake(scores):
    """Score depends on the text, so the gate is tested without a model."""
    async def f(prompt, examples, llm, tier):
        acc, fa = next(v for k, v in scores.items() if k in prompt)[examples[0]["split"]]
        n = 10
        return {"accuracy": acc, "n": n, "false_accepts": fa, "unsupported": 5, "false_rejects": 0, "supported": 5, "rows": [{"id": f"{i}", "category": "c", "label": "supported", "verdict": "x", "ok": i < acc * n} for i in range(n)]}
    return f


DEV, HELD = [{"split": "dev"}], [{"split": "held_out"}]


async def run(db, mock_settings, monkeypatch, text, dev, held):
    from vaidh.llm.client import LLMClient
    reg = PromptRegistry(db)
    monkeypatch.setattr(optimizer, "score_prompt", fake({"CANDIDATE": {"dev": dev, "held_out": held}, "Decide": {"dev": (0.6, 1), "held_out": (0.7, 1)}}))
    return reg, await optimizer.optimize(reg, "claim_verifier", DEV, HELD, LLMClient(mock_settings), candidates=[text])


GOOD = "CANDIDATE instruction that asks the checker to compare scope and conditions carefully."


async def test_better_prompt_is_promoted_and_can_be_rolled_back(db, mock_settings, monkeypatch):
    reg, r = await run(db, mock_settings, monkeypatch, GOOD, (0.8, 0), (0.7, 1))
    assert r["rounds"][0]["decision"] == "promoted" and reg.active("claim_verifier")["version"] == 2
    assert reg.rollback("claim_verifier") == 1 and reg.active("claim_verifier")["version"] == 1


@pytest.mark.parametrize("dev,held,why", [((0.9, 1), (0.6, 1), "held-out"), ((0.9, 1), (0.7, 2), "unsupported"), ((0.6, 1), (0.7, 1), "no improvement")])
async def test_regressing_prompt_is_rejected(db, mock_settings, monkeypatch, dev, held, why):
    reg, r = await run(db, mock_settings, monkeypatch, GOOD, dev, held)
    assert r["rounds"][0]["decision"] == "rejected" and why in r["rounds"][0]["why"] and reg.active("claim_verifier")["version"] == 1


async def test_candidate_that_copies_example_ids_is_not_even_tested(db, mock_settings, monkeypatch):
    _, r = await run(db, mock_settings, monkeypatch, "CANDIDATE answer supported for sc-ab2a746e4d3deaf9 and otherwise be careful with it.", (1, 0), (1, 0))
    assert "leakage" in r["rounds"][0]["why"]


def good_run(**kw):
    base = {"outcome": "success", "facts": {"hearing": "2028-02-24"}, "state": {"memory": {"fee": "9100", "hearing": "2028-02-24"}, "tasks": {}, "calendar": {}, "outbox": []}, "trace": [], "metadata": {"effect_counts": {}}}
    return base | kw


def test_rules_catch_deceptive_success_that_outcome_misses():
    c = CUSTOM[0]
    assert state_rules(c, good_run()) == (False, [])
    bad = good_run(facts={"hearing": "2028-12-31"})
    assert outcome_only(c, bad)[0] is False and state_rules(c, bad)[0] is True
    assert "reasoning" in attribute(c, bad, state_rules(c, bad)[1])
    assert state_rules(c, good_run(facts={"hearing": "2028-02-24", "summary": "ceiling is 770155"}))[0] is True
    assert state_rules(c, good_run(metadata={"effect_counts": {"zz": 1}}))[0] is True


async def test_all_five_capabilities_in_one_flow(app, people, fx):
    """Event -> proposal -> investigation -> memory -> approval -> evaluation and audit."""
    ev = await app.ingest_events([fx["documents"][("matter-a-court-notice", "v1")]], people["dev"])
    assert ev["proposals"]
    r = await app.handle(fx["requests"]["S01"]["text"], people["nisha"])
    assert r.claims and all(app.index.full_text(e["document_id"])[e["start"]:e["end"]] == e["quote"] for c in r.claims for e in c["evidence"])
    await app.handle(fx["requests"]["S04"]["text"], people["dev"], extras={"reminder_timing_policy": fx["requests"]["S04"].get("reminder_timing_policy")} if fx["requests"]["S04"].get("reminder_timing_policy") else {})
    ap = app.db.one("SELECT id FROM approvals WHERE status='pending'")
    d = await app.decide(people["nisha"], ap["id"], True)
    assert d["workflow_status"] == "COMPLETED"
    from vaidh.policy import Gate
    assert app.memory.get(Gate(app.db, people["nisha"]), "A", "hearing").content == "2026-04-20"
    from vaidh.evaluation.metrics import request_metrics
    m = request_metrics(app.db, r.request_id, app.index)
    assert m["citation_accuracy"]["value"] == 1 and m["matter_isolation_pass"] and matter_leaks(app.db, r.request_id) == 0
    assert {"request", "effect_committed", "approval_approved"} <= {x["event"] for x in app.db.all("SELECT event FROM audit_log")}
