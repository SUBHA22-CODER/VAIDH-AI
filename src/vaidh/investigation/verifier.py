"""Claim checks. Source existence, passage support and wording scope are three separate questions."""
import re

from .. import facts
from ..llm.client import LLMClient
from ..schemas.core import Tier
from ..schemas.evidence import Claim, EvidenceSpan, Verdict
from .extractor import numbered
from .index import ResearchIndex, stems

UNIVERSAL = re.compile(r"\b(always|every|never|necessarily|in all cases|all cases|any circumstances|automatically|absolute(?:ly)?|invariably|conclusively|under no)\b", re.I)
CONDITIONAL = re.compile(r"\b(if|unless|where|when|provided|subject to|may|merely|only|alleges?|able to establish|prima facie|not always|on facts|depends?|whether|can|could|disputed?)\b", re.I)
EXCEPTION = re.compile(r"not (?:be )?(?:an? )?(?:absolute|always|necessarily)|merely|unless|except|however|even (?:after|if|though)|not barred|cannot be rejected|distinguish", re.I)
COURT_SAYS = re.compile(r"\b(court|bench|judge)\b.{0,30}\b(held|holds|ruled|found|decided|concluded)", re.I)
VERDICT_SCHEMA = {"type": "object", "properties": {"verdict": {"type": "string", "enum": ["supported", "contradicted", "insufficient"]}}, "required": ["verdict"], "additionalProperties": False}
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
        "outcome_only": bool(ev) and all(e.role in ("RPC", "PREAMBLE") for e in ev) and len(c & t) < 3,
        "numbers_ok": all(facts.grounded_value(n, text) for n in re.findall(r"\b\d[\d,]{2,}\b", claim)),
    }


async def model_verdict(llm: LLMClient, prompt: str, claim: str, ev: list[EvidenceSpan], tier: Tier) -> str:
    if not ev:
        return "insufficient"
    def offline():
        k = rule_checks(claim, ev)
        if k["universal_claim"] and k["evidence_has_exception"]:
            return {"verdict": "contradicted"}
        return {"verdict": "supported" if k["overlap"] >= 0.6 and not k["outcome_only"] else "insufficient"}
    r = await llm.chat(prompt, f"Evidence:\n{numbered(ev, 700)}\n\nClaim: {claim}", tier=tier, max_tokens=24, schema=VERDICT_SCHEMA, purpose="claim_verifier", offline=offline)
    return (r.data or {}).get("verdict", "insufficient")


def gate(claim: Claim, verdict: str, spans_ok: bool, enabled: bool = True) -> Claim:
    """Groundedness gate: combine the model's verdict with the rule checks; disagreement never becomes 'verified'."""
    k = claim.checks | {"model_verdict": verdict, "spans_exact": spans_ok}
    claim.checks = k
    if not enabled:  # ablation: trust the model
        claim.status = {"supported": Verdict.VERIFIED, "contradicted": Verdict.CONTRADICTED}.get(verdict, Verdict.UNSUPPORTED)
        claim.confidence = 0.9 if verdict == "supported" else 0.2
        return claim
    if not claim.evidence or not spans_ok or not k["numbers_ok"]:
        st, conf = Verdict.UNSUPPORTED, 0.0
    elif k["outcome_only"]:
        st, conf = Verdict.UNSUPPORTED, 0.1
    elif k["universal_claim"] and k["evidence_has_exception"]:
        st, conf = Verdict.CONTRADICTED, 0.15
    elif verdict == "contradicted":
        st, conf = (Verdict.HUMAN_REVIEW, 0.35) if k["overlap"] >= 0.7 and not k["universal_claim"] else (Verdict.CONTRADICTED, 0.15)
    elif verdict == "supported":
        flags = k["universal_claim"] + k["drops_condition"] + k["argument_as_holding"] + (k["overlap"] < 0.3)
        st, conf = (Verdict.VERIFIED, 0.9) if not flags else (Verdict.HEDGED, max(0.4, 0.75 - 0.15 * flags))
    else:
        st, conf = (Verdict.HEDGED, 0.45) if k["overlap"] >= 0.75 and not k["universal_claim"] else (Verdict.UNSUPPORTED, 0.2)
    claim.status, claim.confidence = st, round(conf * (0.8 + 0.04 * max((e.authority for e in claim.evidence), default=0)), 2)
    return claim


async def verify(llm: LLMClient, prompt: str, index: ResearchIndex | None, claim: Claim, tier: Tier, enabled: bool = True, client_texts: dict | None = None) -> Claim:
    ok = bool(claim.evidence) and all(span_exists(index, e, (client_texts or {}).get((e.document_id, e.source_version))) for e in claim.evidence)
    claim.checks |= rule_checks(claim.text, claim.evidence)
    k = claim.checks
    # The rules already settle these; do not spend a model call on them.
    settled = enabled and (not ok or k["outcome_only"] or (k["universal_claim"] and k["evidence_has_exception"]))
    verdict = "not_called" if settled else await model_verdict(llm, prompt, claim.text, claim.evidence, tier)
    return gate(claim, verdict, ok, enabled)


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
