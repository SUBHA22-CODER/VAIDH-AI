"""Turn numbered passages into findings that point at exact spans. The model returns passage ids, never quotes."""
import re

from ..llm.client import LLMClient
from ..schemas.core import Tier
from ..schemas.evidence import Claim, EvidenceSpan
from .index import stems

FINDING_SCHEMA = {"type": "object", "properties": {"findings": {"type": "array", "maxItems": 4, "items": {"type": "object", "properties": {
    "claim": {"type": "string", "maxLength": 240}, "ids": {"type": "array", "items": {"type": "string"}, "maxItems": 3},
    "stance": {"type": "string", "enum": ["supports", "opposes", "qualifies"]}}, "required": ["claim", "ids", "stance"], "additionalProperties": False}}},
    "required": ["findings"], "additionalProperties": False}
ISSUE_SCHEMA = {"type": "object", "properties": {"issues": {"type": "array", "minItems": 1, "maxItems": 3, "items": {"type": "object", "properties": {
    "issue": {"type": "string", "maxLength": 80}, "query": {"type": "string", "maxLength": 80}, "contrary": {"type": "boolean"}},
    "required": ["issue", "query", "contrary"], "additionalProperties": False}}}, "required": ["issues"], "additionalProperties": False}

ROLE_LABEL = {"ARG_PETITIONER": "a party's argument", "ARG_RESPONDENT": "a party's argument", "RATIO": "court's reasoning", "ANALYSIS": "court's reasoning", "RPC": "court's order",
              "RLC": "lower court", "FAC": "facts", "PRE_RELIED": "earlier case relied on", "PRE_NOT_RELIED": "earlier case distinguished", "ISSUE": "question framed", "STA": "statute"}


def clip(t: str, n: int = 340) -> str:
    t = " ".join(t.split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " ..."


def numbered(spans: list[EvidenceSpan], n: int = 340) -> str:
    return "\n".join(f"[{s.ref}] ({s.title.split(' vs')[0][:40]}, {ROLE_LABEL.get(s.role, 'passage')}) {clip(s.quote, n)}" for s in spans)


def tidy(text: str, cap: int) -> str:
    """Length limits can cut a sentence and leave a stray token. End at the last complete clause instead."""
    t = re.sub(r"[^\x00-\u024f\u2010-\u2030\u20b9]+.*$", "", text, flags=re.S).strip()
    if t != text.strip() or len(text) >= cap - 1:
        cut = max(t.rfind(". "), t.rfind("; "), t.rfind(", "))
        t = t[:cut] if cut > 50 else t
    return t.rstrip(" ,;") + ("" if t.endswith(".") else ".") if t else ""


async def plan_issues(llm: LLMClient, prompt: str, question: str, tier: Tier) -> list[dict]:
    r = await llm.chat(prompt, question, tier=tier, max_tokens=200, schema=ISSUE_SCHEMA, purpose="issue_planner",
                       offline={"issues": [{"issue": question[:120], "query": " ".join(sorted(stems(question)))[:100], "contrary": False}]})
    return (r.data or {}).get("issues", [])[:3]


async def write_findings(llm: LLMClient, prompt: str, question: str, spans: list[EvidenceSpan], tier: Tier) -> list[Claim]:
    by = {s.ref: s for s in spans}
    def offline():  # extractive: quote the strongest reasoning passages as they are
        good = [s for s in spans if s.role in ("RATIO", "ANALYSIS", "PRE_RELIED") and len(clip(s.quote, 10**6)) < 239][:4]  # a cut sentence could lose its condition
        return {"findings": [{"claim": clip(s.quote, 240), "ids": [s.ref], "stance": "qualifies"} for s in good]}
    r = await llm.chat(prompt, f"Proposition: {question}\n\nPassages:\n{numbered(spans)}", tier=tier, max_tokens=340, schema=FINDING_SCHEMA, purpose="finding_writer", offline=offline)
    out = []
    for f in (r.data or {}).get("findings", []):
        ids = list(dict.fromkeys(x for i in f["ids"] for x in re.findall(r"E\d+", i)))
        if tidy(f["claim"], 240):
            out.append(Claim(text=tidy(f["claim"], 240), evidence=[by[i] for i in ids if i in by], stance=f["stance"], checks={"unknown_ids": [i for i in ids if i not in by]}))
    return out
