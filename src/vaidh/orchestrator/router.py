"""Pick execution mode, model tier and the smallest tool subset. Build and validate the dependency graph."""
import re

from ..llm.client import LLMClient
from ..schemas.core import Complexity, ExecutionMode, PlanStep, Route, Tier

# capability -> (description for the planner, hard dependencies, tools)
CAPABILITIES: dict[str, tuple[str, list[str], list[str]]] = {
    "matter_facts": ("read the matter documents and compare the parties' accounts", [], ["list_matter_documents", "read_matter_document", "recall_memory"]),
    "legal_research": ("search judgments for authorities and contrary positions", [], ["search_judgments", "find_passages", "follow_citations", "case_unit"]),
    "check_passage": ("check whether one offered passage supports a claim", [], ["read_passage", "case_unit"]),
    "draft_brief": ("write or update the matter brief from facts and research", ["matter_facts"], ["recall_memory"]),
    "track_followups": ("list agreed follow-ups, owners, dates and gaps", ["matter_facts"], ["recall_memory"]),
    "prepare_reminder": ("propose a hearing reminder for approval", ["matter_facts"], ["recall_memory"]),
    "check_status": ("check whether an action was really saved", [], ["check_receipt"]),
    "client_status": ("tell the client their own open items", ["matter_facts"], ["recall_memory"]),
    "open_artifact": ("open a saved draft or note if the reader is allowed", [], []),
    "review_changes": ("report changes, checked claims, saved actions and open items", [], ["recall_memory"]),
    "answer_question": ("answer a short question from matter records", ["matter_facts"], ["recall_memory", "search_matter"]),
    "ask_clarification": ("ask the user for missing information", [], []),
    "record_approval": ("record a trusted approval", [], []),
    "execute_action": ("execute an approved action", ["record_approval"], ["execute_action", "check_receipt"]),
}
MODEL_CHOOSABLE = [c for c in CAPABILITIES if c not in ("record_approval", "execute_action")]  # the model can never plan a write
PLAN_SCHEMA = {"type": "object", "properties": {"steps": {"type": "array", "minItems": 1, "maxItems": 5, "items": {"type": "object", "properties": {
    "capability": {"type": "string", "enum": MODEL_CHOOSABLE}, "depends_on": {"type": "array", "items": {"type": "string", "enum": MODEL_CHOOSABLE}, "maxItems": 3}, "reason": {"type": "string", "maxLength": 70}},
    "required": ["capability", "depends_on", "reason"], "additionalProperties": False}}}, "required": ["steps"], "additionalProperties": False}


def validate_plan(steps: list[dict]) -> tuple[list[PlanStep], list[str]]:
    """Repair a proposed plan: drop unknown or repeated work, add missing prerequisites, break cycles. Returns the defects found."""
    defects, want = [], {}
    for s in steps:
        c = s.get("capability")
        if c not in CAPABILITIES:
            defects.append(f"unknown capability {c}")
        elif c in want:
            defects.append(f"repeated {c}")
        else:
            want[c] = s
    if "ask_clarification" in want and len(want) > 1:
        want.pop("ask_clarification")  # do the available work; gaps are reported in the answer
    queue = list(want)
    while queue:
        for dep in CAPABILITIES[queue.pop()][1]:
            if dep not in want:
                defects.append(f"missing prerequisite {dep}")
                want[dep] = {"capability": dep, "depends_on": [], "reason": "required input"}
                queue.append(dep)
    if "draft_brief" in want and "legal_research" in want:
        want["draft_brief"].setdefault("depends_on", [])
        want["draft_brief"]["depends_on"] = list({*want["draft_brief"]["depends_on"], "legal_research"})
    hard = {c: set(CAPABILITIES[c][1]) & set(want) for c in want}
    deps = {c: hard[c] | ({d for d in s.get("depends_on", []) if d in want and d != c} if c in ("draft_brief", "track_followups", "answer_question", "client_status") else set()) for c, s in want.items()}
    order, done = [], set()
    while len(order) < len(want):
        ready = [c for c in want if c not in done and deps[c] <= done]
        if not ready:
            defects.append("dependency cycle")
            c = next(c for c in want if c not in done)
            deps[c] = hard[c] & done
            ready = [c]
        order += ready
        done |= set(ready)
    return [PlanStep(id=c, capability=c, depends_on=sorted(deps[c]), reason=want[c].get("reason", "")) for c in order], defects


# words that show a person is asking about something the application did
LEDGER_WORDS = re.compile(r"\b(?:sav|creat|sent|send|receipt|remind|record|went through|go through|duplicate|done yet)", re.I)


async def make_plan(llm: LLMClient, prompt: str, text: str, est: dict, hints: list[dict]) -> tuple[list[PlanStep], list[str], str]:
    """Clear requests use the rule plan for free. Unfamiliar ones, or complex ones, are planned by the model and repaired by code."""
    rule = [{"capability": c, "depends_on": [], "reason": "matched request wording"} for c in est["capabilities"]]
    if est["capabilities"] and est["complexity"] in (Complexity.SIMPLE, Complexity.MATTER_WORKFLOW) or est["signals"].get("trusted_approval_record"):
        steps, defects = validate_plan(rule)
        return steps, [], "rules"
    caps = "\n".join(f"- {c}: {CAPABILITIES[c][0]}" for c in MODEL_CHOOSABLE)
    lessons = "".join(f"\nLesson from earlier work: {h['strategy']}" for h in hints)
    r = await llm.chat(prompt, f"Capabilities:\n{caps}{lessons}\n\nRequest: {text}", tier=Tier.FAST, max_tokens=260, schema=PLAN_SCHEMA, purpose="planner",
                       offline={"steps": rule or [{"capability": "answer_question", "depends_on": [], "reason": "default"}]})
    got = (r.data or {}).get("steps", [])
    steps, defects = validate_plan(got)
    if [s.capability for s in steps] == ["check_status"] and not LEDGER_WORDS.search(text):
        defects.append("model checked the ledger for a question about the file")
        steps, _ = validate_plan([{"capability": "answer_question", "depends_on": [], "reason": "a question about the file"}])
    missing = [x for x in rule if x["capability"] not in {s.capability for s in steps}]
    if missing:  # the request names this work explicitly; the model may add steps but not lose these
        defects.append("model omitted " + ", ".join(m["capability"] for m in missing))
        steps, _ = validate_plan([s.model_dump() for s in steps] + missing)
    if rule:  # and it may not pad an understood request with unrelated work
        allowed = {c["capability"] for c in rule} | {d for c in rule for d in CAPABILITIES[c["capability"]][1]}
        extra = [s.capability for s in steps if s.capability not in allowed]
        if extra:
            defects.append("model added unneeded " + ", ".join(extra))
            steps, _ = validate_plan([s.model_dump() for s in steps if s.capability in allowed])
    return steps, defects, "rules+model" if rule else "model"


def select_route(est: dict, steps: list[PlanStep], intent: str) -> Route:
    roots = [s for s in steps if not s.depends_on]
    cx = est["complexity"]
    mode = ExecutionMode.PARALLEL if len(roots) > 1 else ExecutionMode.SEQUENTIAL if len(steps) > 1 else ExecutionMode.SINGLE_AGENT
    research = any(s.capability in ("legal_research", "check_passage", "draft_brief") for s in steps)
    tier = Tier.REASONING if research or cx == Complexity.COMPLEX else Tier.FAST
    tools = sorted({t for s in steps for t in CAPABILITIES[s.capability][2]})
    return Route(complexity=cx, intent=intent, mode=mode, tier=tier, tools=tools, signals=est["signals"])
