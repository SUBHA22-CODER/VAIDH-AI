"""Scoring for the memory experiment. Dates are compared as dates, and numbers as whole numbers."""
import re

from vaidh import facts
from vaidh.evaluation.metrics import ratio


def norm(t: str) -> str:
    return facts.norm(t).replace("inr ", "").lower()


def mentions(text: str, value: str, year: int = 2026) -> bool:
    """Does the text state this value? `year` completes a date written without one."""
    want = facts.dates(value, year)
    if want:
        return want[0] in facts.dates(text, year)
    return re.search(rf"(?<![\d,]){re.escape(norm(value))}(?![\d])", norm(text)) is not None


def score_answer(answer: str, accepted: list[str], outdated: list[str], year: int) -> tuple[bool, bool]:
    """Returns (correct, outdated)."""
    old = any(mentions(answer, x, year) for x in outdated)
    if accepted == ["unknown"]:
        good = "unknown" in norm(answer)
    else:
        good = any(mentions(answer, x, year) for x in accepted) and not old
    return good, old and not good


def score_rows(items: list[tuple], context: str, year: int = 2026) -> tuple[list, list]:
    """items: (question, accepted, outdated, answer). Returns one row per question, and the metrics."""
    rows = []
    for q, ok, old, answer in items:
        good, stale = score_answer(answer, ok, old, year)
        held = None if ok == ["unknown"] else any(mentions(context, x, year) for x in ok if len(x) > 1)  # a lone digit proves nothing in a long text
        rows.append({"question": q, "answer": answer, "accepted": ok, "correct": good, "stale": stale, "in_context": held})
    need = [r for r in rows if r["in_context"] is not None]
    ms = [ratio("answer_accuracy", sum(r["correct"] for r in rows), len(rows)), ratio("memory_recall", sum(r["in_context"] for r in need), len(need)),
          ratio("information_loss", sum(not r["in_context"] for r in need), len(need)), ratio("stale_or_wrong_source_errors", sum(r["stale"] for r in rows), len(rows))]
    return rows, ms
