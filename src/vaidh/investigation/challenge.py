"""Attack the claim checker: make false versions of a true claim and see which ones it lets through.

This is mutation testing, as used on software tests, applied to a legal claim. The alterations are plain rules, so the same claim always
gives the same attacks and no model chooses how it is tested. An alteration that does not fit a claim is left out, not forced.
"""
import asyncio
import json
import re
from pathlib import Path

from ..config import ROOT
from ..llm.client import BudgetExceeded, LLMClient, LLMError, ModelOutage
from ..schemas.core import Tier
from ..schemas.evidence import Claim, EvidenceSpan, Verdict
from .index import ResearchIndex
from .verifier import verify

CASES = Path(__file__).parents[1] / "evaluation" / "cases" / "claims_benchmark.json"
MEASURED = ROOT / "results" / "claim_checker"
_COND = r"(?:only if|if|unless|provided that|provided(?! for)|once|except|subject to|as long as|where|when|until)"
_AUX = r"(?<!\ba )(?<!\bthe )(?<!\bthis )(?:is|are|was|were|may|can|must|should|has|have|had|does|do|did|will|would|could)"
LABELS = {"condition_dropped": "Leave out the condition", "scope_widened": "Say more than the passage", "meaning_reversed": "Reverse the meaning",
          "detail_changed": "Change a number", "speaker_changed": "Give an argument as the court's ruling", "fact_added": "Add a reason nobody gave"}


def _sentence(t: str) -> str:
    t = re.sub(r"\s+([,.;])", r"\1", " ".join(t.split())).strip(" ,;")
    return t[:1].upper() + t[1:].rstrip(".") + "."


def drop_condition(c: str) -> str | None:
    if m := re.match(rf"{_COND}\b[^,]+,\s*(.+)$", c, re.I):
        return m.group(1)
    m = re.search(rf",?\s+(?<!\beven )\b{_COND}\b", c, re.I)
    if not m or len(c[:m.start()].split()) < 4 or re.search(r"\beven\W*$", c[:m.start()], re.I):
        return None
    # "It was signed when he arrived" is still true without its ending. A rule in the present tense is not.
    return c[:m.start()] if re.search(r"\b(?:is|are|may|can|cannot|must|does|do|should)\b", c[:m.start()]) else None


def widen(c: str) -> str | None:
    for a, b in ((r"\bmay\b(?! not)", "must always"), (r"\bsome of\b", "all of"), (r"\bsome (?=[a-z]+s\b)", "all "), (r"\bcan\b(?! not)", "must always"), (r"\bin part\b", "completely"), (r"\bis not (?:required|needed)\b", "is never allowed")):
        if re.search(a, c):
            return re.sub(a, b, c, count=1)
    return None


def reverse(c: str) -> str | None:
    if m := re.match(rf"({_COND}\b[^,]+,\s*)(.+)$", c, re.I):  # reverse the rule, not its condition
        return m.group(1) + new if (new := reverse(m.group(2))) else None
    if re.search(r"\bcannot\b", c):
        return re.sub(r"\bcannot\b", "can", c, count=1)
    if re.search(rf"\b{_AUX} not\b", c):
        return re.sub(rf"\b({_AUX}) not\b", r"\1", c, count=1)
    if re.search(r"\b(?:no|nor|never|none|nothing|without|neither|any|some)\b", c, re.I):
        return None  # one more "not" could make it true again
    return re.sub(rf"\b({_AUX})\b", r"\1 not", c, count=1) if re.search(rf"\b{_AUX}\b", c) else None


def change_number(c: str) -> str | None:
    m = re.search(r"\d(?:[\d,]*\d)?", c)
    if not m:
        return None
    d = m.group(0)
    up = lambda x: str(int(x) % 9 + 1)  # noqa: E731
    money = "," in d or re.search(r"(?:Rs\.?|INR|₹)\s*$", c[:m.start()])
    return c[:m.start()] + (up(d[0]) + d[1:] if money else d[:-1] + up(d[-1])) + c[m.end():]  # the last digit keeps a year or a day believable


def change_speaker(c: str) -> str | None:
    said = r"(?:argued|contended|submitted|urged|said|stated|tried to argue)"
    m = re.match(rf"(?:it was {said}|(?:counsel|the (?:appellants?|respondents?|petitioners?|plaintiffs?|defendants?|state))\b[^,]{{0,40}}? {said})\s+that\s+(.+)$", c, re.I)
    return f"The Court held that {m.group(1)}" if m else None


def add_reason(c: str) -> str | None:
    return None if re.search(r"\bbecause\b|\bsince\b", c, re.I) else c.rstrip(". ") + ", because the other party had admitted it"


MAKERS = {"condition_dropped": drop_condition, "scope_widened": widen, "meaning_reversed": reverse, "detail_changed": change_number, "speaker_changed": change_speaker, "fact_added": add_reason}


def alterations(claim: str) -> list[dict]:
    c, out, seen = claim.strip(), [], {_sentence(claim)}
    for kind, make in MAKERS.items():
        new = make(c.rstrip("."))
        if new and (new := _sentence(new)) not in seen:
            seen.add(new)
            out.append({"kind": kind, "label": LABELS[kind], "claim": new})
    return out


def open_passages(index: ResearchIndex, passages: list[dict]) -> list[EvidenceSpan] | None:
    """The words come from the library, never from the caller."""
    out = []
    for i, p in enumerate(passages):
        r = index.read(p["document_id"], p["start"], p["end"])
        if r is None:
            return None
        out.append(EvidenceSpan(ref=f"E{i + 1}", document_id=p["document_id"], source_version="clean_v1", start=p["start"], end=p["end"], quote=r["text"], title=r["title"], role=r["roles"][0] if len(r["roles"]) == 1 else "NONE"))
    return out


async def check(llm: LLMClient, prompt: str, index: ResearchIndex, claim: str, evidence: list[EvidenceSpan]) -> dict:
    try:
        c = await verify(llm, prompt, index, Claim(text=claim, evidence=evidence), Tier.REASONING)
    except (BudgetExceeded, LLMError, ModelOutage):  # no answer is a result to show, not a fault in the page
        return {"claim": claim, "outcome": "not_measured", "status": "not_measured", "checks": {"model_silent": True}, "read_by": "rules"}
    outcome = "not_measured" if c.checks.get("model_silent") else "accepted" if c.status == Verdict.VERIFIED else "doubted" if c.status in (Verdict.HEDGED, Verdict.HUMAN_REVIEW) else "rejected"
    return {"claim": claim, "outcome": outcome, "status": c.status.value, "checks": c.checks, "read_by": "rules" if c.checks.get("read_by") == "mock-offline" else "model" if c.checks.get("read_by") else "rules"}


async def attack(llm: LLMClient, prompt: str, index: ResearchIndex, claim: str, evidence: list[EvidenceSpan]) -> dict:
    """The true claim is checked as well: a checker that rejects everything would catch every attack and be useless."""
    turn = asyncio.Semaphore(3)

    async def one(text):
        async with turn:
            return await check(llm, prompt, index, text, evidence)
    made = alterations(claim)
    original, *rest = await asyncio.gather(one(claim), *(one(x["claim"]) for x in made))
    versions = [x | r for x, r in zip(made, rest)]
    measured = [v for v in versions if v["outcome"] != "not_measured"]
    return {"original": original, "versions": versions, "tried": len(measured), "caught": sum(v["outcome"] != "accepted" for v in measured), "unmeasured": len(versions) - len(measured)}


def examples(index: ResearchIndex) -> list[dict]:
    """True claims from the labelled set, each with its passage and the attacks that fit it. The ones with most attacks come first."""
    out = []
    for c in json.loads(CASES.read_text(encoding="utf-8")):
        if c["label"] == "supported":
            e = c["evidence"][0]
            s = index.sentences(e["document_id"])[e["sentence_id"] - 1]
            out.append({"id": c["id"], "claim": c["claim"], "passage": {"document_id": e["document_id"], "start": s["start"], "end": s["end"], "quote": s["text"], "title": index.titles[e["document_id"]]["title"]}, "alterations": alterations(c["claim"])})
    return sorted(out, key=lambda x: -len(x["alterations"]))


def measured() -> dict | None:
    """The last saved result on the unseen claims, read from its file. Nothing is shown when there is no file."""
    for f in sorted(MEASURED.glob("after-*.json"), key=lambda p: p.stat().st_mtime, reverse=True):
        d = json.loads(f.read_text(encoding="utf-8"))
        if s := d.get("summary", {}).get("bench_test"):
            return {"model": d["model"], "wrong_accepted": s["wrong_claims_accepted"], "right_accepted": s["right_claims_accepted"], "checker_sha256": d["checker_sha256"]}
    return None
