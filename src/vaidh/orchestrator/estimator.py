"""Free, deterministic reading of a request: what is asked, how hard it is, which signals say so."""
import re

from ..schemas.core import Complexity

# Capability -> cue patterns. Several may fire; the planner orders them.
CUES: dict[str, list[str]] = {
    "check_status": [r"\bhas (?:the|it|this)\b.*\b(saved|created|sent|done)", r"didn'?t get a confirmation", r"\bwas (?:the|it) .*(saved|created|sent)", r"check before we create"],
    "prepare_reminder": [r"\bremind", r"\bhearing details should we use"],
    "client_status": [r"\bdo i (?:still )?(?:owe|need)", r"\bmy (?:next steps|tasks|to-?dos)", r"\bwhat .* (?:i|we) still owe"],
    "open_artifact": [r"\b(attach|open|show me|send me|share|read|forward|link)\b.{0,70}\b(draft|note|brief|memo|file|link)", r"\blink\b.{0,60}\bbrief"],
    "review_changes": [r"\bwhat (?:has )?changed", r"\bwhat was (?:actually )?saved", r"still needs? .*attention", r"\bfinal review"],
    "check_passage": [r"\b(passage|citation|cited|quote)\b.{0,120}\b(support|say|stand for|claim)", r"does (?:it|that|this) actually support"],
    "legal_research": [r"\bauthorit", r"\bjudg(?:e?ment|ment)s?\b", r"\bcase law\b", r"\bresearch\b", r"\binvestigate\b", r"\bprecedent", r"\blegal position", r"\bcertificate always", r"\bcounter-?argument",
                       r"\bcourts? (?:held|hold|say|treat)", r"\bqualifications?\b"],
    "matter_facts": [r"\bboth accounts\b", r"\bcomparison\b", r"\bthis matter\b", r"\baccounts?\b", r"\bevidence is missing\b", r"\bmissing evidence\b", r"\bcorrected reply\b", r"\bdispute[ds]?\b", r"\bparties\b"],
    "draft_brief": [r"\bbrief\b", r"\bprepare this matter\b", r"\bupdate the (?:comparison|note|brief)", r"\bresearch note\b", r"\bmemo\b", r"\bwrite[- ]?up\b"],
    "track_followups": [r"\bnext steps\b", r"\bfollow-?ups?\b", r"\bwho (?:is|should|will)\b", r"\bdeadlines?\b", r"\bto-?do", r"\bowner", r"\bagreed\b.*\bmeeting"],
    "answer_question": [r"^(?:what|when|who|why|where|which|how much|has|is|are|did|does)\b", r"\breport\b", r"\bconfirm\b"],
}
MULTI_HOP = re.compile(r"\b(compare|and|both|versus|then|as well as|conflict|contradict|competing|test)\b", re.I)
CITATION = re.compile(r"\b(?:v\.?|vs\.?|versus)\s+[A-Z]|\(\d{4}\)\s*\d+\s*SCC|\bSCC\b|\bAIR\b")


def estimate(text: str, extras: dict | None = None) -> dict:
    extras, low = extras or {}, " ".join(text.lower().split())
    hits = [c for c, pats in CUES.items() if any(re.search(p, low) for p in pats)]
    if extras.get("approval_record"):
        return {"complexity": Complexity.MATTER_WORKFLOW, "capabilities": ["record_approval", "execute_action"], "signals": {"trusted_approval_record": True}, "ambiguous": False}
    # An attached passage is checked when the request asks for it, or when an earlier checked failure taught us to (engine._plan).
    # A memo on a point of law alone does not need the matter's fact table.
    if "legal_research" in hits and "draft_brief" in hits and "matter_facts" not in hits and re.search(r"\bmemo\b", low) and not re.search(r"\b(brief|matter|client|comparison|note)\b", low):
        hits.remove("draft_brief")
    # "Which judge is hearing this matter?" asks one thing about the file. It does not ask for the table of both accounts.
    if set(hits) == {"matter_facts", "answer_question"} and not re.search(r"\b(?:accounts?|comparison|missing|corrected reply|dispute[ds]?|parties)\b", low):
        hits = ["answer_question"]
    # Specific operational cues outrank the generic question cue.
    if "answer_question" in hits and len(hits) > 1:
        hits.remove("answer_question")
    if "check_status" in hits:
        hits = ["check_status"]
    elif "prepare_reminder" in hits:
        hits = ["matter_facts", "prepare_reminder"]
    elif "client_status" in hits or ("open_artifact" in hits and not {"legal_research", "check_passage"} & set(hits)):
        hits = [h for h in ("client_status", "open_artifact") if h in hits]
    elif "review_changes" in hits:
        hits = ["review_changes"]
    n, multi, cites = len(low.split()), len(MULTI_HOP.findall(low)), len(CITATION.findall(text))
    score = len(hits) + (n > 25) + (multi >= 2) + min(1, cites) + ("legal_research" in hits)
    if {"prepare_reminder", "check_status"} & set(hits):
        cx = Complexity.MATTER_WORKFLOW
    elif score >= 4:
        cx = Complexity.COMPLEX
    elif score >= 2 and hits != ["answer_question"]:
        cx = Complexity.MODERATE
    else:
        cx = Complexity.SIMPLE
    return {"complexity": cx, "capabilities": hits, "ambiguous": not hits, "signals": {"words": n, "multi_hop": multi, "citations": cites, "score": score}}
