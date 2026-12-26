from enum import Enum

from pydantic import BaseModel


class EvidenceSpan(BaseModel):
    """text[start:end] == quote in exactly this source version."""
    ref: str = ""
    document_id: str
    source_version: str
    start: int
    end: int
    quote: str
    title: str = ""
    citation: str = ""
    sentence_id: int | None = None
    role: str = "NONE"
    authority: int = 3
    source_kind: str = "court"  # court | client
    matter_id: str | None = None
    visibility: str = "public_research"
    score: float = 0.0


class Verdict(str, Enum):
    VERIFIED = "verified"
    HEDGED = "hedged"
    CONTRADICTED = "contradicted"
    UNSUPPORTED = "unsupported"
    HUMAN_REVIEW = "human_review"


class Claim(BaseModel):
    text: str
    evidence: list[EvidenceSpan] = []
    stance: str = "supports"
    status: Verdict = Verdict.UNSUPPORTED
    confidence: float = 0.0
    checks: dict = {}
    conflict: bool = False
