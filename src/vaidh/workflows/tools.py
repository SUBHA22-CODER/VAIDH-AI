"""Tool registry: typed arguments, timeouts, retries with backoff, circuit breaker, budget and trace."""
import asyncio
import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ValidationError

from ..db.database import Database, dumps, now


class ToolError(RuntimeError):
    transient = False


class TransientToolError(ToolError):
    transient = True


class ToolUnavailable(ToolError):
    pass


class WriteTimeout(ToolError):
    """The caller got no answer. The write may or may not have happened, so never retry blindly: reconcile."""


class ToolBudgetExceeded(ToolError):
    pass


class Tool(BaseModel):
    model_config = {"arbitrary_types_allowed": True}
    name: str
    description: str
    args_model: Any
    handler: Callable
    writes: bool = False


class Tracer:
    def __init__(self, db: Database, request_id: str):
        self.db, self.request_id, self.n = db, request_id, 0

    def event(self, agent: str, action: str, inp: Any = None, out: Any = None, status: str = "ok", error: str | None = None,
              latency_ms: float = 0, started_at: float | None = None) -> None:
        self.n += 1
        self.db.insert("traces", {"request_id": self.request_id, "step_index": self.n, "agent_name": agent, "action": action, "input_json": dumps(inp),
                                  "output_json": dumps(out)[:6000], "status": status, "error": error, "latency_ms": round(latency_ms, 1),
                                  "started_at": started_at or time.time(), "created_at": now()})


class ToolRegistry:
    BREAK_AFTER = 2

    def __init__(self, tracer: Tracer, timeout_s: float = 20, retries: int = 2, max_calls: int | None = None):
        self.tools: dict[str, Tool] = {}
        self.tracer, self.timeout_s, self.retries, self.max_calls = tracer, timeout_s, retries, max_calls
        self.calls = 0
        self.failures: dict[str, int] = {}
        self.fault: Callable[[str, dict], None] | None = None  # sandbox fault injection, set only by runners and tests

    def add(self, name: str, description: str, args_model: type[BaseModel], handler: Callable, writes: bool = False) -> None:
        self.tools[name] = Tool(name=name, description=description, args_model=args_model, handler=handler, writes=writes)

    def available(self, names: list[str] | None = None) -> list[str]:
        return [n for n in self.tools if (names is None or n in names) and self.failures.get(n, 0) < self.BREAK_AFTER]

    async def call(self, name: str, agent: str = "engine", **args: Any) -> Any:
        t0, started = time.perf_counter(), time.time()
        def log(status, out=None, err=None):
            self.tracer.event(agent, f"tool:{name}", args, out, status, err, (time.perf_counter() - t0) * 1000, started)
        if self.max_calls is not None and self.calls >= self.max_calls:
            log("blocked", err="tool budget")
            raise ToolBudgetExceeded(f"tool-call budget {self.max_calls} reached")
        self.calls += 1
        tool = self.tools.get(name)
        if tool is None:
            log("error", err="unknown tool")
            raise ToolUnavailable(f"unknown tool {name}")
        if self.failures.get(name, 0) >= self.BREAK_AFTER:
            log("skipped", err="circuit open")
            raise ToolUnavailable(f"{name}: circuit open after repeated failures")
        try:
            parsed = tool.args_model(**args)
        except ValidationError as e:
            log("error", err=f"bad arguments: {e.errors()[0]['msg']}")
            why = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()[:3])
            raise ToolError(f"{name}: invalid arguments: {why}") from e
        for attempt in range(1 if tool.writes else self.retries + 1):  # writes are reconciled, not retried
            if attempt:
                if self.max_calls is not None and self.calls >= self.max_calls:
                    break
                self.calls += 1
                await asyncio.sleep(0.05 * 2 ** attempt)
            try:
                if self.fault:
                    self.fault(name, args)
                r = tool.handler(parsed)
                out = await asyncio.wait_for(r, self.timeout_s) if asyncio.iscoroutine(r) else r
                self.failures.pop(name, None)
                log("ok", out)
                return out
            except (TransientToolError, asyncio.TimeoutError) as e:
                err = str(e) or "timeout"
                log("retry" if attempt < self.retries and not tool.writes else "error", err=err)
            except ToolUnavailable as e:
                self.failures[name] = self.BREAK_AFTER
                log("error", err=str(e))
                raise
            except ToolError as e:
                log("error", err=str(e))
                raise
        self.failures[name] = self.failures.get(name, 0) + 1
        raise ToolUnavailable(f"{name} failed after retries: {err}")
