"""The model must point at the words it relied on. Code checks those words, and a bad or missing reading never becomes 'verified'."""
import asyncio

import pytest

from vaidh.db.database import Database
from vaidh.evaluation.prompt_registry import PromptRegistry
from vaidh.investigation import verifier as v
from vaidh.prompts import DEFAULTS
from vaidh.schemas.core import Tier
from vaidh.schemas.evidence import Claim, EvidenceSpan, Verdict

TEXT = "The delay does not bar the suit, provided that notice was given within thirty days of the breach."


def span(text=TEXT, role="NONE"):
    return EvidenceSpan(ref="E1", document_id="d", source_version="clean_v1", start=0, end=len(text), quote=text, role=role, title="T")


class Reply:
    degraded, model, text = False, "some-model", ""

    def __init__(self, **data):
        self.data = data


class Model:
    def __init__(self, degraded=False, **data):
        self.reply = Reply(**data)
        self.reply.degraded = degraded

    async def chat(self, *a, **k):
        self.asked = k
        return self.reply


def judge(monkeypatch, claim, text=TEXT, **reply):
    monkeypatch.setattr(v, "span_exists", lambda *a: True)
    return asyncio.run(v.verify(Model(**reply), "p", None, Claim(text=claim, evidence=[span(text)]), Tier.REASONING))


GOOD = "Delay does not bar the suit if notice was given within thirty days of the breach."


def test_sound_reading_is_verified_and_keeps_its_words(monkeypatch):
    c = judge(monkeypatch, GOOD, quote="does not bar the suit", change="none", verdict="supported")
    assert c.status == Verdict.VERIFIED and c.checks["words_found"] and c.checks["deciding_words"] == "does not bar the suit"


@pytest.mark.parametrize("reply", [
    dict(quote="the suit is always allowed", change="none", verdict="supported"),  # words that are not in the passage
    dict(quote="", change="none", verdict="supported"),
    dict(quote="does not bar the suit", change="condition_dropped", verdict="supported"),  # the reading contradicts itself
    dict(quote="does not bar the suit", change="none", verdict="supported", degraded=True),  # simple rules answered, not the model
])
def test_doubtful_reading_is_never_verified(monkeypatch, reply):
    assert judge(monkeypatch, GOOD, **reply).status == Verdict.HEDGED


def test_party_argument_told_as_fact_is_not_verified(monkeypatch):
    text = "It was argued that the respondent had no genuine need for the shop in question."
    r = dict(quote="had no genuine need", change="none", verdict="supported")
    assert judge(monkeypatch, "The respondent had no genuine need for the shop.", text, **r).status == Verdict.HEDGED
    assert judge(monkeypatch, "It was argued that the respondent had no genuine need for the shop.", text, **r).status == Verdict.VERIFIED


def test_shortened_quotation_must_keep_its_order():
    assert v.words_found("delay does not bar ... within thirty days", [span()])
    assert not v.words_found("within thirty days ... delay does not bar", [span()])
    assert not v.words_found("the suit", [span()])  # two words decide nothing


def test_model_has_room_to_answer(monkeypatch):
    m = Model(quote="does not bar the suit", change="none", verdict="supported")
    asyncio.run(v.audit(m, "p", GOOD, [span()], Tier.REASONING))
    assert m.asked["max_tokens"] >= 300


def test_saved_database_gets_a_newer_default_prompt(tmp_path):
    db = Database(tmp_path / "a.db")
    PromptRegistry(db)
    db.run("UPDATE prompt_versions SET content='old wording' WHERE prompt_name='claim_verifier'")
    reg = PromptRegistry(db)
    assert reg.active("claim_verifier")["content"] == DEFAULTS["claim_verifier"] and reg.active("claim_verifier")["version"] == 2
    assert reg.rollback("claim_verifier") == 1
    assert PromptRegistry(db).active("claim_verifier")["version"] == 1  # a person's rollback is respected


def test_learned_prompt_is_not_replaced(tmp_path):
    db = Database(tmp_path / "a.db")
    reg = PromptRegistry(db)
    reg.activate("claim_verifier", reg.add("claim_verifier", "learned wording", "automatic"), "test")
    db.run("UPDATE prompt_versions SET content='old wording' WHERE prompt_name='claim_verifier' AND version=1")
    assert PromptRegistry(db).active("claim_verifier")["content"] == "learned wording"


class TwoAnswers:
    class s:
        check_conditions = True

    def __init__(self, second):
        self.purposes, self.second = [], second

    async def chat(self, *a, purpose, **k):
        self.purposes.append(purpose)
        return Reply(**(dict(quote="does not bar the suit", change="none", verdict="supported") if purpose == "claim_verifier" else self.second))


@pytest.mark.parametrize("second,want", [
    (dict(condition="provided that notice was given", in_claim=False, claim_too_wide=True), Verdict.HEDGED),
    (dict(condition="provided that notice was given", in_claim=True, claim_too_wide=False), Verdict.VERIFIED),
    (dict(condition="only on the first Monday of May", in_claim=False, claim_too_wide=True), Verdict.VERIFIED),  # an invented condition holds nothing back
])
def test_second_question_on_conditions(monkeypatch, second, want):
    monkeypatch.setattr(v, "span_exists", lambda *a: True)
    m = TwoAnswers(second)
    c = asyncio.run(v.verify(m, "p", None, Claim(text="Delay does not bar the suit.", evidence=[span()]), Tier.REASONING))
    assert c.status == want and m.purposes == ["claim_verifier", "condition_checker"]


def test_second_question_is_off_until_it_is_measured():
    from vaidh.config import Settings
    assert Settings(_env_file=None).check_conditions is False


def test_no_second_question_without_a_limiting_word(monkeypatch):
    monkeypatch.setattr(v, "span_exists", lambda *a: True)
    m = TwoAnswers({})
    asyncio.run(v.verify(m, "p", None, Claim(text="Delay does not bar the suit.", evidence=[span("The delay does not bar the suit at all.")]), Tier.REASONING))
    assert m.purposes == ["claim_verifier"]
