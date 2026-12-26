"""Binds the tool registry to one actor, one request. Access control lives in the handlers, below the model."""
from typing import Any, Literal

from pydantic import BaseModel, Field

from .config import Settings
from .db.database import Database
from .ingest import UNITS
from .investigation.index import ResearchIndex
from .memory.retriever import recall
from .memory.store import MemoryStore
from .policy import Gate
from .workflows.approvals import ActionService
from .workflows.tools import ToolError, ToolRegistry, ToolUnavailable, Tracer
from .workspace import DocumentStore


class SearchArgs(BaseModel):
    query: str = Field(min_length=2)
    profile: Literal["plain", "metadata"] = "metadata"
    k: int = Field(8, ge=1, le=20)
    mode: Literal["hybrid", "lexical", "dense"] = "hybrid"
class PassageArgs(BaseModel):
    query: str
    document_ids: list[str]
    k: int = Field(6, ge=1, le=20)
    direction: Literal["limits", "holds"] | None = None
    exclude: list[tuple[str, int]] = []
class ReadArgs(BaseModel):
    document_id: str
    start: int = 0
    end: int = 800
class DocArg(BaseModel):
    document_id: str
class UnitArgs(BaseModel):
    unit_id: Literal[UNITS]
    document_id: str
class NoArgs(BaseModel):
    pass
class QueryArgs(BaseModel):
    query: str
class MatterDocArgs(BaseModel):
    document_id: str
    version: str | None = None
class ActionArgs(BaseModel):
    action_id: str


def build_tools(db: Database, gate: Gate, tracer: Tracer, s: Settings, index: ResearchIndex | None, docs: DocumentStore, memory: MemoryStore, actions: ActionService) -> ToolRegistry:
    t = ToolRegistry(tracer, s.tool_timeout_s, s.tool_retries, s.max_tool_calls)
    matters = gate.actor.allowed_matters

    def need() -> ResearchIndex:
        if index is None:
            raise ToolUnavailable("research library is not available")
        return index

    def read_passage(a: ReadArgs) -> Any:
        r = need().read(a.document_id, a.start, a.end)
        if r is None:
            raise ToolError("passage not found")
        return r

    def unit(a: UnitArgs) -> Any:
        try:
            return need().unit(a.unit_id, a.document_id)
        except KeyError as e:
            raise ToolError(str(e)) from e

    def read_doc(a: MatterDocArgs) -> Any:
        d = docs.read(gate, a.document_id, a.version)
        if d is None:
            raise ToolError("document not found or not permitted")
        return {k: d[k] for k in ("doc_id", "version", "kind", "status", "text", "visibility")}

    t.add("search_judgments", "Search 230 Supreme Court judgments. Returns ranked chunks.", SearchArgs, lambda a: need().search(a.query, a.profile, a.k, a.mode))
    t.add("find_passages", "Best exact sentences for a query inside given judgments.", PassageArgs, lambda a: [p.model_dump() for p in need().passages(a.query, a.document_ids, a.k, direction=a.direction, exclude=set(a.exclude))])
    t.add("read_passage", "Read judgment text by character range.", ReadArgs, read_passage)
    t.add("follow_citations", "Cases cited by a judgment and whether the library holds them.", DocArg, lambda a: need().cited(a.document_id))
    t.add("case_unit", f"One saved analysis of a judgment. unit_id is one of {', '.join(UNITS)}.", UnitArgs, unit)
    t.add("list_matter_documents", "List the matter documents you may read.", NoArgs, lambda a: [{k: d[k] for k in ("doc_id", "version", "kind")} for d in docs.list(gate)])
    t.add("search_matter", "Search the matter documents you may read.", QueryArgs, lambda a: docs.search(gate, a.query))
    t.add("read_matter_document", "Read one matter document.", MatterDocArgs, read_doc)
    t.add("recall_memory", "Recall saved matter facts relevant to a query.", QueryArgs,
          lambda a: [{"key": m.key, "content": m.content, "status": m.status, "source": f"{m.source_doc_id}:{m.source_version}", "score": sc} for x in matters for sc, m in recall(memory, gate, a.query, x)])
    t.add("execute_action", "Execute an already approved sandbox action.", ActionArgs, lambda a: actions.execute(gate.actor, a.action_id), writes=True)
    t.add("check_receipt", "Check the ledger for a saved effect.", ActionArgs, lambda a: actions.receipt(a.action_id, matters) or {"action_id": a.action_id, "saved": False})
    return t
