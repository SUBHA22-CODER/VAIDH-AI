from pydantic import BaseModel


class MemoryItem(BaseModel):
    id: str
    memory_type: str  # semantic | episodic | working
    matter_id: str | None
    scope: str
    key: str
    content: str
    source_doc_id: str | None = None
    source_version: str | None = None
    authority: int = 0
    confidence: float = 0.5
    verified: bool = False
    status: str = "active"  # active | superseded | unconfirmed | stale | deleted
    metadata: dict = {}


class Lesson(BaseModel):
    """A transferable strategy, never a copied answer."""
    signature: list[str]
    failure_mode: str
    strategy: str
    directive: dict = {}  # machine-readable effect on planning
    source_request: str
    verified_by: str


class ContextPack(BaseModel):
    text: str
    tokens: int
    original_tokens: int
    included: list[str]
    dropped: list[str]
