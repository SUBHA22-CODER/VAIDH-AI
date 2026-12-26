"""The memory experiment's scorer. A right answer in another date format is right, and a stray digit is not a room."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "experiments"))
from scoring import mentions, score_answer  # noqa: E402


def test_a_date_counts_in_any_format():
    for text in ("2031-05-04", "4 May 2031", "4 May", "May 4, 2031", "on 04 May 2031."):
        assert mentions(text, "2031-05-04", year=2031), text
    assert not mentions("5 May 2031", "2031-05-04", year=2031)


def test_a_room_number_is_not_found_inside_another_number():
    assert mentions("Room 7", "room 7") and not mentions("held on 7 May", "room 7")


def test_old_and_unknown_answers():
    ok, old = ["4 may 2031", "2031-05-04"], ["2 may 2031", "2031-05-02"]
    assert score_answer("4 May 2031", ok, old, year=2031) == (True, False)
    assert score_answer("2 May 2031", ok, old, year=2031) == (False, True)
    assert score_answer("unknown", ok, old, year=2031) == (False, False)
    assert score_answer("unknown", ["unknown"], old, year=2031) == (True, False)
    assert score_answer("INR 500", ["500"], ["1,500"], year=2031) == (True, False)
    assert score_answer("INR 1,500", ["500"], ["1,500"], year=2031) == (False, True)
