"""Claim checks. Source existence, passage support and wording scope are three separate questions."""
import re

from .. import facts
from ..llm.client import LLMClient
from ..prompts import DEFAULTS
from ..schemas.core import Tier
from ..schemas.evidence import Claim, EvidenceSpan, Verdict
from .extractor import numbered
from .index import ResearchIndex, stems

UNIVERSAL = re.compile(r"\b(always|every|never|necessarily|in all cases|all cases|any circumstances|automatically|absolute(?:ly)?|invariably|conclusively|under no)\b", re.I)
CONDITIONAL = re.compile(r"\b(if|unless|where|when|provided|subject to|may|merely|only|alleges?|able to establish|prima facie|not always|on facts|depends?|whether|can|could|disputed?)\b", re.I)
EXCEPTION = re.compile(r"not (?:be )?(?:an? )?(?:absolute|always|necessarily)|merely|unless|except|however|even (?:after|if|though)|not barred|cannot be rejected|distinguish", re.I)
COURT_SAYS = re.compile(r"\b(court|bench|judge)\b.{0,30}\b(held|holds|ruled|found|decided|concluded)", re.I)
ARGUED = re.compile(r"(?<!rightly )(?<!correctly )\b(?:(?:it (?:was|is|has been)(?: (?!rightly|correctly)\w+)?|counsel\b[^.]{0,60}?) (?:argued|submitted|contended|urged|pointed out|stated)|(?:appellant|respondent|petitioner|plaintiff|defendant|state)s?'?s? (?:case|contention|submission|plea)\b[^.]{0,60}? (?:was|is) that|sought to argue)", re.I)
ATTRIBUTED = re.compile(r"\b(argu\w+|submi\w+|conten\w+|urged|claim(?:s|ed)|sa(?:ys|id)|stat(?:es|ed)|alleg\w+|according to|assert\w+|case (?:was|is)|plea\w*|counsel)\b", re.I)
CHANGES = ["none", "condition_dropped", "scope_widened", "speaker_changed", "detail_changed", "fact_added", "meaning_reversed", "different_subject"]
# The order matters: the model must point at the words, then name the change, and only then give a verdict.
VERDICT_SCHEMA = {"type": "object", "properties": {"quote": {"type": "string"}, "change": {"type": "string", "enum": CHANGES}, "verdict": {"type": "string", "enum": ["supported", "contradicted", "insufficient"]}},
                  "required": ["quote", "change", "verdict"], "additionalProperties": False}
LIMITS = re.compile(r"\b(?:if|unless|provided|except|subject to|only|where|when|until|in the event|in case|so long as|as long as|once|without)\b", re.I)
LIMIT_SCHEMA = {"type": "object", "properties": {"condition": {"type": "string"}, "in_claim": {"type": "boolean"}, "claim_too_wide": {"type": "boolean"}}, "required": ["condition", "in_claim", "claim_too_wide"], "additionalProperties": False}
AUDIT_TOKENS = 400  # some models think before they write; a small limit cuts the answer off
ARGUMENT = {"ARG_PETITIONER", "ARG_RESPONDENT"}


def span_exists(index: ResearchIndex | None, s: EvidenceSpan, client_text: str | None = None) -> bool:
    text = client_text if s.source_kind == "client" else (index.full_text(s.document_id) if index and s.source_version == "clean_v1" else None)
    return text is not None and text[s.start:s.end] == s.quote


def fuzzy_locate(quote: str, text: str) -> tuple[int, int] | None:
    """Find a quote allowing only whitespace differences. A paraphrase is not a quote."""
    toks = [re.escape(t) for t in quote.split()]
    m = re.search(r"\s+".join(toks), text) if toks else None
    return (m.start(), m.end()) if m else None


def rule_checks(claim: str, ev: list[EvidenceSpan]) -> dict:
    """Free checks that need no model."""
    text = " ".join(e.quote for e in ev)
    c, t = stems(claim), stems(text)
    return {
        "overlap": round(len(c & t) / max(1, len(c)), 2),
        "universal_claim": bool(UNIVERSAL.search(claim)) and not re.search(r"\bnot\b.{0,40}" + UNIVERSAL.pattern, claim, re.I),
        "evidence_has_exception": bool(EXCEPTION.search(text)),
        "drops_condition": bool(re.search(r"\b(if|unless|able to establish|satisf\w+ the|provided)\b", text, re.I)) and not CONDITIONAL.search(claim),
        "argument_as_holding": bool(ev) and all(e.role in ARGUMENT for e in ev) and bool(COURT_SAYS.search(claim)),
        "argument_as_fact": bool(ARGUED.search(text)) and not ATTRIBUTED.search(claim),
        "outcome_only": bool(ev) and all(e.role in ("RPC", "PREAMBLE") for e in ev) and len(c & t) < 3,
        "numbers_ok": all(facts.grounded_value(n, text) for n in re.findall(r"\b\d[\d,]{2,}\b", claim)),
    }


def _plain(t: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", t.lower()).split())


def words_found(quote: str, ev: list[EvidenceSpan]) -> bool:
    """Every part of the quotation, split where the model shortened it, is in one passage in that order."""
    parts = [p for p in (_plain(x) for x in re.split(r"\.{2,}|\u2026", quote)) if p]
    if sum(len(p.split()) for p in parts) < 3:
        return False
    return any(re.search(r"\b" + r"\b.*\b".join(map(re.escape, parts)) + r"\b", _plain(e.quote)) for e in ev)


async def audit(llm: LLMClient, prompt: str, claim: str, ev: list[EvidenceSpan], tier: Tier) -> dict:
    """The model's reading of one claim: the words it relied on, what the claim changed, and a verdict. Code then checks that those words exist."""
    if not ev:
        return {"verdict": "insufficient"}
    def offline():
        k = rule_checks(claim, ev)
        v = "contradicted" if k["universal_claim"] and k["evidence_has_exception"] else "supported" if k["overlap"] >= 0.6 and not k["outcome_only"] else "insufficient"
        return {"quote": "", "change": "none", "verdict": v}
    r = await llm.chat(prompt, f"Evidence:\n{numbered(ev, 700)}\n\nClaim: {claim}", tier=tier, max_tokens=AUDIT_TOKENS, schema=VERDICT_SCHEMA, purpose="claim_verifier", offline=offline)
    d = r.data or {}
    out = {"verdict": d.get("verdict", "insufficient"), "change": d.get("change", "none"), "read_by": r.model}
    if r.degraded:
        out["model_silent"] = True
    elif r.model != "mock-offline":
        out |= {"deciding_words": d.get("quote", ""), "words_found": words_found(d.get("quote", ""), ev)}
    return out


async def missing_condition(llm: LLMClient, prompt: str, claim: str, ev: list[EvidenceSpan], tier: Tier) -> dict:
    """A second, narrow question for a claim that is about to pass: does the passage limit the rule in a way the claim does not say?
    The general question misses this most often. It is asked only when the passage has a limiting word, so most claims cost nothing more."""
    if not any(LIMITS.search(e.quote) for e in ev):
        return {}
    r = await llm.chat(prompt, f"Evidence:\n{numbered(ev, 700)}\n\nClaim: {claim}", tier=tier, max_tokens=AUDIT_TOKENS, schema=LIMIT_SCHEMA, purpose="condition_checker", offline=lambda: {"condition": "", "in_claim": True, "claim_too_wide": False})
    d = r.data or {}
    if r.degraded:
        return {"model_silent": True}
    # A condition the model made up cannot hold a claim back.
    if d.get("claim_too_wide") and not d.get("in_claim") and words_found(d.get("condition", ""), ev):
        return {"change": "condition_dropped", "missing_condition": d["condition"]}
    return {}


async def model_verdict(llm: LLMClient, prompt: str, claim: str, ev: list[EvidenceSpan], tier: Tier) -> str:
    return (await audit(llm, prompt, claim, ev, tier))["verdict"]


def gate(claim: Claim, verdict: str, spans_ok: bool, enabled: bool = True, reading: dict | None = None) -> Claim:
    """Groundedness gate: combine the model's verdict with the rule checks; disagreement never becomes 'verified'."""
    k = claim.checks | {"model_verdict": verdict, "spans_exact": spans_ok} | {x: y for x, y in (reading or {}).items() if x != "verdict"}
    claim.checks = k
    if not enabled:  # ablation: trust the model
        claim.status = {"supported": Verdict.VERIFIED, "contradicted": Verdict.CONTRADICTED}.get(verdict, Verdict.UNSUPPORTED)
        claim.confidence = 0.9 if verdict == "supported" else 0.2
        return claim
    # A reading counts when the model answered and the words it points at are really in the passage. It then outranks the word-matching guesses.
    sound = bool(k.get("words_found"))
    changed = k.get("change", "none") != "none"
    if not claim.evidence or not spans_ok or not k["numbers_ok"]:
        st, conf = Verdict.UNSUPPORTED, 0.0
    elif k["outcome_only"]:
        st, conf = Verdict.UNSUPPORTED, 0.1
    elif k["universal_claim"] and k["evidence_has_exception"]:
        st, conf = Verdict.CONTRADICTED, 0.15
    elif verdict == "contradicted":
        st, conf = (Verdict.HUMAN_REVIEW, 0.35) if k["overlap"] >= 0.7 and not k["universal_claim"] and not (sound and changed) else (Verdict.CONTRADICTED, 0.15)
    elif verdict == "supported":
        guesses = 0 if sound and not changed else k["universal_claim"] + k["drops_condition"] + (k["overlap"] < 0.3)
        flags = guesses + k["argument_as_holding"] + bool(k.get("argument_as_fact")) + changed + (k.get("words_found") is False) + bool(k.get("model_silent"))
        st, conf = (Verdict.VERIFIED, 0.9) if not flags else (Verdict.HEDGED, max(0.4, 0.75 - 0.15 * flags))
    else:
        st, conf = (Verdict.HEDGED, 0.45) if k["overlap"] >= 0.75 and not k["universal_claim"] and not (sound and changed) else (Verdict.UNSUPPORTED, 0.2)
    claim.status, claim.confidence = st, round(conf * (0.8 + 0.04 * max((e.authority for e in claim.evidence), default=0)), 2)
    return claim


async def verify(llm: LLMClient, prompt: str, index: ResearchIndex | None, claim: Claim, tier: Tier, enabled: bool = True, client_texts: dict | None = None) -> Claim:
    ok = bool(claim.evidence) and all(span_exists(index, e, (client_texts or {}).get((e.document_id, e.source_version))) for e in claim.evidence)
    claim.checks |= rule_checks(claim.text, claim.evidence)
    k = claim.checks
    # The rules already settle these; do not spend a model call on them.
    settled = enabled and (not ok or k["outcome_only"] or (k["universal_claim"] and k["evidence_has_exception"]))
    reading = {"verdict": "not_called"} if settled else await audit(llm, prompt, claim.text, claim.evidence, tier)
    if enabled and getattr(getattr(llm, "s", None), "check_conditions", False) and reading["verdict"] == "supported" and reading.get("words_found") and reading.get("change") == "none":
        reading |= await missing_condition(llm, DEFAULTS["condition_checker"], claim.text, claim.evidence, tier)
    return gate(claim, reading["verdict"], ok, enabled, reading)


def contradictions(claims: list[Claim]) -> list[tuple[int, int]]:
    """Accepted findings that pull in opposite directions on overlapping subject matter."""
    live = [(i, c) for i, c in enumerate(claims) if c.status in (Verdict.VERIFIED, Verdict.HEDGED)]
    out = []
    for a, (i, x) in enumerate(live):
        for j, y in live[a + 1:]:
            if {x.stance, y.stance} >= {"supports", "opposes"} and len(stems(x.text) & stems(y.text)) >= 3:
                x.conflict = y.conflict = True
                out.append((i, j))
    return out


def verify_citation(index: ResearchIndex, citation: str) -> dict:
    """Does a cited case exist in the library, or at least in a judgment that cites it?"""
    target = index.resolve_case(citation)
    if target:
        return {"status": "in_library", "document_id": target, "title": index.titles[target]["title"]}
    want = {w for w in re.findall(r"[a-z]{4,}", citation.lower())} - {"limited", "state", "union", "india"}
    for r in index.db.all("SELECT document_id,data FROM annotations WHERE unit_id='citations'"):
        for name in re.findall(r'"case_name": "([^"]+)"', r["data"]):
            have = set(re.findall(r"[a-z]{4,}", name.lower()))
            if len(want) >= 2 and len(want & have) >= max(2, 0.6 * len(want)):
                return {"status": "cited_in_library_but_text_unavailable", "cited_by": r["document_id"], "as": name}
    return {"status": "not_found", "note": "possible fabricated or out-of-library citation"}
