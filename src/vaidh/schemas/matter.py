from pydantic import BaseModel


class ActionProposal(BaseModel):
    id: str
    intent: str
    matter_id: str
    payload: dict
    sources: list[dict]
    status: str = "proposed"  # proposed | approved | executed | cancelled | stale | needs_clarification | blocked
    owner: str | None = None
    due: str | None = None
    priority: str = "normal"
    depends_on: list[str] = []
    reason: str = ""


class Alert(BaseModel):
    severity: str
    change_type: str
    summary: str
    affected: dict
    evidence: list[dict]
    recommended_action: str


class Workflow(BaseModel):
    id: str
    idempotency_key: str
    matter_id: str
    workflow_type: str
    status: str
    current_step: int
    state: dict
