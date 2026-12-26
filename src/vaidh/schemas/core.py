from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Complexity(str, Enum):
    SIMPLE = "SIMPLE"
    MODERATE = "MODERATE"
    COMPLEX = "COMPLEX"
    MATTER_WORKFLOW = "MATTER_WORKFLOW"


class ExecutionMode(str, Enum):
    SINGLE_AGENT = "SINGLE_AGENT"
    SEQUENTIAL = "SEQUENTIAL"
    PARALLEL = "PARALLEL"


class Tier(str, Enum):
    FAST = "FAST_LOCAL"
    REASONING = "REASONING"


class Actor(BaseModel):
    """Trusted identity. Built only from fixtures/API config, never from document text."""
    actor_id: str
    name: str = ""
    org: str
    allowed_matters: list[str]
    allowed_visibility: list[str] = ["matter_shared", "team_internal", "lawyer_private"]
    may_approve: bool = False
    may_execute: bool = False


class PlanStep(BaseModel):
    id: str
    capability: str
    depends_on: list[str] = []
    args: dict[str, Any] = {}
    reason: str = ""


class Route(BaseModel):
    complexity: Complexity
    intent: str
    mode: ExecutionMode
    tier: Tier
    tools: list[str]
    signals: dict[str, Any] = {}


class Usage(BaseModel):
    model_calls: int = 0
    cache_hits: int = 0
    degraded_calls: int = 0
    retries: int = 0
    tool_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    max_context_tokens: int = 0
    models: list[str] = []


class AgentResponse(BaseModel):
    request_id: str
    status: str  # success | needs_approval | abstained | refused | failed
    answer: str
    sections: dict[str, Any] = {}
    claims: list[dict] = []
    memory_used: list[dict] = []
    proposals: list[dict] = []
    clarifications: list[str] = []
    route: dict = {}
    plan: list[dict] = []
    usage: Usage = Field(default_factory=Usage)
    latency_ms: float = 0
