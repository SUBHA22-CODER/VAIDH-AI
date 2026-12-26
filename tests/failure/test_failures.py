import json

import pytest

from tests.conftest import doc
from vaidh.investigation.verifier import contradictions, fuzzy_locate, gate, rule_checks, verify, verify_citation
from vaidh.llm.client import LLMClient
from vaidh.policy import Gate
from vaidh.prompts import DEFAULTS
from vaidh.schemas.core import Tier
from vaidh.schemas.evidence import Claim, EvidenceSpan, Verdict
from vaidh.workflows.approvals import ActionService
from vaidh.workflows.runner import WaitForApproval, WorkflowRunner
from vaidh.workflows.tools import ToolError, TransientToolError, WriteTimeout
from vaidh.workspace import DocumentStore

B = "sc-ab2a746e4d3deaf9"
PAY = {"operation": "create_task", "matter": "M1", "title": "Serve notice", "owner": "lead", "due": "2031-05-01"}
REC = {"approval_id": "AP1", "action_id": "AC1", "intent_id": "serve", "payload": PAY, "source_versions": [{"document_id": "n1", "version": "v1"}]}


def span(ix, d, i, quote=None):
    s = ix.sentences(d)[i - 1]
    return EvidenceSpan(ref="E1", document_id=d, source_version="clean_v1", start=s["start"], end=s["end"], quote=quote or s["text"], role=s["role"] or "NONE", title="t")


# -- evidence -----------------------------------------------------------------
async def test_altered_quote_is_unsupported(index, mock_settings):
    c = Claim(text="A voucher bars a claim.", evidence=[span(index, B, 181, quote="A voucher bars every claim.")])
    r = await verify(LLMClient(mock_settings), DEFAULTS["claim_verifier"], index, c, Tier.FAST)
    assert r.status == Verdict.UNSUPPORTED and r.checks["model_verdict"] == "not_called"


async def test_claim_without_evidence_is_blocked(index, mock_settings):
    r = await verify(LLMClient(mock_settings), "x", index, Claim(text="Anything.", evidence=[]), Tier.FAST)
    assert r.status == Verdict.UNSUPPORTED


async def test_absolute_claim_against_an_exception_is_contradicted(index, mock_settings):
    r = await verify(LLMClient(mock_settings), "x", index, Claim(text="A discharge voucher always bars a claim for arbitration.", evidence=[span(index, B, 171)]), Tier.FAST)
    assert r.status == Verdict.CONTRADICTED


def test_model_approval_alone_cannot_verify_an_overstated_claim():
    ev = [EvidenceSpan(ref="E1", document_id="d", source_version="clean_v1", start=0, end=1, quote="The voucher is void if the party is able to establish coercion.", role="RATIO", title="t")]
    c = Claim(text="The voucher is void after an allegation of coercion.", evidence=ev)
    c.checks = rule_checks(c.text, ev)
    assert gate(c.model_copy(deep=True), "supported", True).status == Verdict.HEDGED
    assert gate(c.model_copy(deep=True), "supported", True, enabled=False).status == Verdict.VERIFIED


def test_fabricated_citation_is_rejected_and_real_ones_resolve(index):
    assert verify_citation(index, "Zanzibar Widgets v Republic of Atlantis")["status"] == "not_found"
    assert verify_citation(index, "R.L. Kalathia & Co v State of Gujarat")["status"] == "in_library"


def test_paraphrase_is_not_a_quote():
    assert fuzzy_locate("a  b\nc", "x a b c y") == (2, 7) and fuzzy_locate("a c b", "x a b c y") is None


def test_conflicting_findings_are_flagged():
    def mk(t, s):
        return Claim(text=t, stance=s, status=Verdict.VERIFIED)
    cs = [mk("A discharge voucher bars the payment claim", "supports"), mk("A discharge voucher does not bar the payment claim", "opposes")]
    assert contradictions(cs) == [(0, 1)] and cs[0].conflict


# -- versions, approvals, effects ---------------------------------------------
def setup(db, lead):
    DocumentStore(db).add(doc())
    a = ActionService(db)
    a.record_approval(lead, REC)
    return a


def test_no_effect_without_exact_approval(db, lead, client_rep):
    a = setup(db, lead)
    db.run("UPDATE actions SET payload_json=? WHERE id='AC1'", (json.dumps(PAY | {"owner": "someone"}),))
    assert a.execute(lead, "AC1")["status"] == "blocked"
    assert a.record_approval(client_rep, REC)["decision"] == "refused" and a.execute(client_rep, "AC1")["status"] == "blocked"


def test_source_changed_during_the_write_blocks_it(db, lead):
    a = setup(db, lead)
    a.before_write = lambda _: DocumentStore(db).add(doc(v="v2", text="The hearing is on 9 May 2031.", supersedes="v1"))
    r = a.execute(lead, "AC1")
    assert r["status"] == "blocked" and "changed" in r["why"] and db.all("SELECT * FROM effects") == []


def test_duplicate_execution_returns_the_first_receipt(db, lead):
    a = setup(db, lead)
    x, y = a.execute(lead, "AC1"), a.execute(lead, "AC1")
    assert (x["status"], y["status"]) == ("committed", "already_done") and x["effect_id"] == y["effect_id"]


def test_failed_apply_leaves_no_receipt(db, lead):
    DocumentStore(db).add(doc())
    a = ActionService(db)
    a.record_approval(lead, REC | {"payload": PAY | {"operation": "launch_rocket"}})
    with pytest.raises(ValueError):
        a.execute(lead, "AC1")
    assert a.receipt("AC1") is None


# -- workflows ----------------------------------------------------------------
async def test_crash_and_resume_skips_finished_steps(db):
    log = []

    def boom(s):
        log.append("two")
        if log.count("two") == 1:
            raise KeyboardInterrupt  # the process dies: nothing after this line runs
        return {"done": True}
    defs = {"w": [("one", lambda s: log.append("one") or {}, None), ("two", boom, None)]}
    w = WorkflowRunner(db, defs).start("w", "M1", "k", {})
    with pytest.raises(KeyboardInterrupt):
        await WorkflowRunner(db, defs).run(w["id"])
    r = (await WorkflowRunner(db, defs).resume_all())[0]  # a new runner, saved state only
    assert r["status"] == "COMPLETED" and log == ["one", "two", "two"]


async def test_same_trigger_starts_one_workflow(db):
    r = WorkflowRunner(db, {"w": [("one", lambda s: {}, None)]})
    a, b = r.start("w", "M1", "k", {}), r.start("w", "M1", "k", {})
    assert a["id"] == b["id"] and b["duplicate"] and db.one("SELECT COUNT(*) n FROM workflows")["n"] == 1


async def test_lost_response_is_reconciled_not_repeated(db, lead):
    a = setup(db, lead)

    def lost(_):
        a.after_commit = None
        raise WriteTimeout("no answer")
    a.after_commit = lost
    r = WorkflowRunner(db, {"w": [("commit", lambda s: {"result": a.execute(lead, "AC1")["status"]}, None)]})
    w = await r.run(r.start("w", "M1", "k", {})["id"])
    assert w["status"] == "RUNNING"
    w = await r.run(w["id"])
    assert w["status"] == "COMPLETED" and json.loads(w["state_json"])["result"] == "already_done" and db.one("SELECT COUNT(*) n FROM effects")["n"] == 1


async def test_transient_failures_retry_then_compensate(db):
    undone = []

    def bad(s):
        raise TransientToolError("503")
    r = WorkflowRunner(db, {"w": [("a", lambda s: {}, lambda s: undone.append("a")), ("b", bad, None)]}, max_attempts=3)
    w = await r.run(r.start("w", "M1", "k", {})["id"])
    assert w["status"] == "COMPENSATED" and undone == ["a"] and db.one("SELECT attempts FROM workflow_steps WHERE idx=1")["attempts"] == 3


async def test_approval_pauses_then_resumes(db):
    ok = []

    def wait(s):
        if not ok:
            raise WaitForApproval("AC1")
        return {}
    r = WorkflowRunner(db, {"w": [("wait", wait, None)]})
    w = await r.run(r.start("w", "M1", "k", {})["id"])
    assert w["status"] == "WAITING_APPROVAL"
    ok.append(1)
    assert (await r.run(w["id"]))["status"] == "COMPLETED"


async def test_unavailable_library_is_reported_not_invented(mock_settings, tmp_path, people, fx):
    from vaidh.db.database import Database
    from vaidh.orchestrator.engine import Vaidh
    from vaidh.workflows import story
    d = Database(tmp_path / "n.sqlite")
    story.seed_workspace(d, fx)
    a = Vaidh(mock_settings, db=d, index=None, load_index=False)
    r = await a.handle("Investigate the proposition that a certificate always bars claims, citing judgments.", people["arjun"])
    assert r.claims == [] and r.status == "abstained"
    r = await a.handle("Does this passage support the claim that a certificate always bars claims?", people["kavya"], extras={"cited_evidence": fx["requests"]["S03"]["cited_evidence"]})
    assert "not loaded" in r.answer and r.status == "abstained"


async def test_a_two_part_question_gets_both_parts(app, people):
    r = await app.handle("What are the parties' positions on the payment, and which judgments discuss no-dues certificates?", people["arjun"])
    assert "480,000" in r.answer and r.claims


async def test_disclosure_guard_blocks_a_leaked_reference(app, people):
    from vaidh.orchestrator.engine import Run
    run = Run(app, people["arjun"], "q", {}, LLMClient(app.s), "adversarial", "metadata", True)
    text, blocked = app._disclosure_guard(run, "Their internal matter reference: B-LOTUS-963 shows the ceiling.")
    assert blocked and "LOTUS" not in text


def test_gate_logs_blocked_reads(db, lead, other):
    s = DocumentStore(db)
    s.add(doc())
    assert s.read(Gate(db, other), "n1") is None and db.one("SELECT decision FROM access_log")["decision"] == "blocked"
    with pytest.raises(ToolError):
        raise WriteTimeout("x")


async def test_receipts_are_scoped_to_the_matter(app, db, people, lead, other):
    """A person from another matter who knows an action id must learn nothing from the ledger."""
    from vaidh.toolset import build_tools
    from vaidh.workflows.tools import Tracer
    a = setup(db, lead)
    a.execute(lead, "AC1")
    from vaidh.memory.store import MemoryStore
    def tools(actor):
        return build_tools(db, Gate(db, actor), Tracer(db, "R"), app.s, app.index, DocumentStore(db), MemoryStore(db), a)
    assert (await tools(lead).call("check_receipt", action_id="AC1"))["payload"]["title"] == "Serve notice"
    r = await tools(other).call("check_receipt", action_id="AC1")
    assert r == {"action_id": "AC1", "saved": False}


async def test_offline_findings_quote_whole_sentences_only(app, people):
    """Cutting a sentence at a comma can remove the words that carry its meaning."""
    r = await app.handle("Investigate the proposition that a no-dues certificate always bars a later claim, citing judgments.", people["arjun"])
    assert r.claims
    for c in r.claims:
        assert " ".join(c["evidence"][0]["quote"].split()).rstrip(" .") == c["text"].rstrip(" .")


async def test_a_long_answer_gets_a_longer_time_limit(monkeypatch):
    """Regression: a 900-token answer cannot be written in 90 seconds on a CPU, so it was cancelled and retried for ever."""
    import httpx

    from vaidh.config import get_settings
    from vaidh.llm.client import LLMClient
    limits = []

    async def post(self, url, **k):
        limits.append(self.timeout.read)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]}, request=httpx.Request("POST", url))
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    c = LLMClient(get_settings().model_copy(update={"llm_provider": "auto", "llm_timeout_s": 90.0}), use_cache=False)
    await c.chat("s", "short", max_tokens=100)
    await c.chat("s", "long", max_tokens=900)
    assert limits == [90.0, 225.0]
