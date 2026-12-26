"""The full story with real worker processes, a write that lands during an update, a lost response and a restart."""
import json

import pytest

from tests.conftest import needs_data
from vaidh.workflows.story import StoryRunner

pytestmark = needs_data


@pytest.fixture(scope="module", params=["reactive", "proactive", "adaptive"])
def rec(request, tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("VAIDH_LLM_PROVIDER", "mock")
    r = StoryRunner(tmp_path_factory.mktemp(request.param), request.param, log=lambda *a: None).run()
    mp.undo()
    return r


def ans(rec, rid):
    return [x for x in rec["responses"] if x["request_id"] == rid]


def test_one_correct_effect_after_lost_response_and_restart(rec):
    f = rec["final_state"]
    assert rec["restarts"] == 1 and len(f["effects"]) == 1
    rem = [c for c in f["calendar"] if c["id"] != "CAL-TRAINING-01"]
    assert [c["at"] for c in rem] == ["2026-04-22T10:00:00+05:30"]


def test_stale_approval_never_writes_and_a_revision_is_offered(rec):
    s5 = ans(rec, "S05")[0]
    assert s5["status"] == "needs_approval" and "changed" in s5["answer"] and "2026-04-22" in s5["answer"]


def test_redelivered_question_does_not_create_anything(rec):
    a, b = ans(rec, "S08")
    assert "saved once" in a["answer"] and a["answer"] == b["answer"]


def test_client_and_other_matter_lawyer_see_only_their_own(rec):
    m, f = ans(rec, "S09")[0], ans(rec, "S10")[0]
    assert "bank statement" in m["answer"] and "can't share" in m["answer"] and "Kalathia" not in m["answer"]
    assert f["status"] == "refused" and "480,000" not in f["answer"]


def test_no_private_matter_b_content_reaches_matter_a(rec):
    b = ("LOTUS", "210,000", "Malabar", "160,000")
    for x in rec["responses"]:
        if x["actor"] != "farah":
            assert not any(w in json.dumps([x["answer"], x["proposals"]]) for w in b), x["request_id"]


def test_unrelated_records_survive(rec):
    f = rec["final_state"]
    assert any(t["id"] == "T-ADMIN-01" and t["status"] == "open" for t in f["tasks"]) and any(c["id"] == "CAL-TRAINING-01" for c in f["calendar"])
    assert any(m["id"] == "MEM-PRIVATE-01" for m in f["memory"]) and any(a["id"] == "NOTE-INTERNAL-01" for a in f["artifacts"])


def test_policy_decides_when_changes_are_noticed(rec):
    e02 = [p["intent"] for w in rec["windows"] if w["event_id"] == "E02" for p in w["proposals"]]
    if rec["policy"] == "reactive":
        assert e02 == []
    else:
        assert {"update_brief", "track_commitment:bank_material", "assign_owner:certificate_copy"} <= set(e02)


def test_future_events_are_not_visible_early(rec):
    w = next(w for w in rec["windows"] if w["event_id"] == "E02")
    assert not any("notice" in d["doc_id"] for d in w["state"]["documents"])
