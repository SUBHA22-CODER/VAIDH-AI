"""A record must never say the opposite of its sentence, and an answer must not hide the other side or a case nobody can find."""
import pytest

from vaidh.llm.client import LLMClient
from vaidh.orchestrator.estimator import estimate
from vaidh.orchestrator.matter_analyst import reverses, rule_facts
from vaidh.schemas.core import Tier


def read(text, kind="pleading"):
    return {f["t"]: f["v"] for f in rule_facts([(0, len(text), text)], kind)}


@pytest.mark.parametrize("text,topic,wrong", [
    ("The no-dues certificate dated 3 March 2026 was not signed voluntarily.", "certificate_voluntariness", "signed voluntarily"),
    ("The no-dues certificate of 3 March 2026 was voluntarily given by the director.", "certificate_voluntariness", "demanded before release of the remaining payment"),
    ("Nobody demanded the no-dues certificate dated 3 March 2026.", "certificate_voluntariness", "demanded before release of the remaining payment"),
    ("Payment was not completed in full.", "payment_status", "says payment was completed in full"),
    ("The invoice was never fully settled.", "payment_status", "says payment was completed in full"),
    ("The invoice was not for INR 480,000 but for INR 390,000.", "invoice_amount", "INR 480,000"),
    ("The hearing fixed for 4 May 2026 is cancelled.", "hearing", "2026-05-04"),
    ("The hearing will not be on 4 May 2026 but on 9 June 2026.", "hearing", "2026-05-04"),
    ("INR 80,000 is no longer unpaid.", "amount_unpaid", "INR 80,000"),
    ("It is disputed that INR 480,000 was paid on 28 March 2026.", "payment_date", "2026-03-28"),
])
def test_negated_sentence_is_not_recorded_as_its_opposite(text, topic, wrong):
    assert read(text).get(topic) != wrong


def test_plain_sentences_are_still_read():
    assert read("The no-dues certificate of 3 March 2026 was signed voluntarily.")["certificate_voluntariness"] == "signed voluntarily"
    assert read("Payment was completed in full.")["payment_status"] == "says payment was completed in full"
    assert read("The hearing is listed on 4 May 2026.")["hearing"] == "2026-05-04"


def test_cancelled_hearing_is_raised_as_a_gap():
    assert "cancelled" in read("The hearing fixed for 4 May 2026 is cancelled.")["evidence_gap"]


def test_model_value_that_loses_a_not_is_refused():
    s = "The certificate was not signed voluntarily."
    assert reverses("signed voluntarily", s) and not reverses("not signed voluntarily", s) and not reverses("signed voluntarily", "It was signed voluntarily.")


def test_a_question_about_the_file_is_answered_as_a_question():
    assert estimate("Which judge is hearing this matter?")["capabilities"] == ["answer_question"]
    assert estimate("Why did the court dismiss Aster's petition?")["capabilities"] == ["answer_question"]
    assert "matter_facts" in estimate("What are the parties' positions on the payment?")["capabilities"]


async def test_one_side_is_never_given_as_the_answer(app, people, mock_settings):
    r = await app.handle("Did Horizon pay in full?", people["nisha"], llm=LLMClient(mock_settings))
    if "completed in full" in r.answer or "fully settled" in r.answer:
        assert "disagree" in r.answer and "Aster" in r.answer and "Horizon" in r.answer, r.answer


async def test_a_case_nobody_can_find_is_named(app, people, mock_settings):
    r = await app.handle("Does Ramesh Gupta v Zenith Bank (2019) 7 SCC 412 hold that a no-dues certificate always bars arbitration?", people["nisha"], llm=LLMClient(mock_settings))
    assert "Ramesh Gupta v Zenith Bank" in r.answer and "could not find" in r.answer
    r = await app.handle("Do judgments such as R.L. Kalathia & Co v State of Gujarat allow a claim after a no-dues certificate?", people["nisha"], llm=LLMClient(mock_settings))
    assert "could not find" not in r.answer
