from pydantic import BaseModel


class MetricResult(BaseModel):
    name: str
    value: float | None
    numerator: float | None = None
    denominator: float | None = None


class PromptVersion(BaseModel):
    id: int
    prompt_name: str
    version: int
    content: str
    is_active: bool
    parent_version: int | None
    origin: str
    metrics: dict = {}


class EvalRun(BaseModel):
    id: str
    suite_name: str
    metrics: dict
    passed: bool
