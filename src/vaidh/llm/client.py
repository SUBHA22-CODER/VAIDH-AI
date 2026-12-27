"""One async LLM interface over any OpenAI-compatible server, with an explicit offline fallback.

Every caller passes `offline`: the deterministic answer to use when no model is reachable. A fallback is
always marked `degraded`, so it can never be mistaken for a model result in traces or experiments.
"""
import asyncio
import contextlib
import hashlib
import json
import re
import sqlite3
import time
import weakref
from functools import lru_cache
from typing import Any

import httpx
from pydantic import BaseModel

from ..config import Settings, get_settings
from ..schemas.core import Tier, Usage
from .models import estimate_tokens, registry


_TURNS: weakref.WeakKeyDictionary = weakref.WeakKeyDictionary()  # event loop -> {limit: semaphore}


def _turn(limit: int) -> asyncio.Semaphore:
    """Model servers on one computer share its cores. Two at once can be far slower than one after the other, so calls take turns."""
    return _TURNS.setdefault(asyncio.get_running_loop(), {}).setdefault(limit, asyncio.Semaphore(limit))


@lru_cache(maxsize=4)
def _cache_at(path: str) -> sqlite3.Connection:
    """One open cache file for the whole program, not one for every request."""
    c = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=15)
    c.execute("CREATE TABLE IF NOT EXISTS c(k TEXT PRIMARY KEY, v TEXT)")
    return c


class ModelOutage(RuntimeError):
    """Strict mode only: the server is down or rejects requests. This is an infrastructure fault, not a model result."""


class BudgetExceeded(RuntimeError):
    pass


class LLMError(RuntimeError):
    pass


class MalformedOutput(LLMError):
    """Decoding is deterministic, so asking the same model again would give the same text."""


class LLMResult(BaseModel):
    text: str
    data: Any = None
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: float = 0
    cached: bool = False
    degraded: bool = False
    fallback_from: str | None = None
    error: str | None = None


_used_up: dict[tuple[str, str], float] = {}  # models that said their daily limit is reached, and when they said it


class LLMClient:
    def __init__(self, settings: Settings | None = None, *, max_calls: int | None = None, use_cache: bool | None = None,
                 force_tier: Tier | None = None):
        self.s = settings or get_settings()
        self.models = registry(self.s)
        self.usage = Usage()
        self.max_calls = max_calls
        self.force_tier = force_tier
        self.log: list[dict] = []
        self._cache = None
        if self.s.llm_cache if use_cache is None else use_cache:
            self._cache = _cache_at(str(self.s.state / "llm_cache.sqlite"))

    # -- public ---------------------------------------------------------------
    async def chat(self, system: str, user: str, *, tier: Tier = Tier.FAST, max_tokens: int = 300, schema: dict | None = None,
                   purpose: str = "", offline: Any = None) -> LLMResult:
        tier = self.force_tier or tier
        if schema:
            system += " Reply with compact JSON on one line."  # indentation would waste output tokens
        body = {"messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "temperature": self.s.temperature, "seed": self.s.seed, "max_tokens": max_tokens}
        if schema:
            body["response_format"] = {"type": "json_schema", "json_schema": {"name": "out", "schema": schema, "strict": True}}
        return await self.complete(body, tier=tier, want_json=schema is not None, purpose=purpose, offline=offline)

    async def complete(self, body: dict, *, tier: Tier, want_json: bool, purpose: str, offline: Any) -> LLMResult:
        ctx = estimate_tokens("".join(m["content"] for m in body["messages"]))
        self.usage.max_context_tokens = max(self.usage.max_context_tokens, ctx)
        if self.s.llm_provider == "mock":
            await asyncio.sleep(0)  # yield as a real call would, so independent steps still interleave
            res = self._offline(offline, "mock-offline")
            return self._record(res, purpose, body)
        order = [tier] if self.s.llm_strict else [tier, Tier.FAST if tier == Tier.REASONING else Tier.REASONING]
        err, outage = None, False
        for i, t in enumerate(order):
            spec = self.models[t]
            for attempt in range(self.s.llm_retries + 1):
                key = hashlib.sha256(json.dumps([spec.name, body], sort_keys=True).encode()).hexdigest()
                if self._cache and (hit := self._cache.execute("SELECT v FROM c WHERE k=?", (key,)).fetchone()):
                    res = LLMResult(**json.loads(hit[0]))
                    res.cached = True
                    return self._record(res, purpose, body)
                if self.max_calls is not None and self.usage.model_calls >= self.max_calls:
                    raise BudgetExceeded(f"model-call budget {self.max_calls} reached")
                self.usage.model_calls += 1  # failed calls and retries count too
                try:
                    res = await self._http(spec, body, want_json)
                    if i:
                        res.fallback_from = self.models[tier].name
                    if self._cache:
                        self._cache.execute("INSERT OR REPLACE INTO c VALUES(?,?)", (key, res.model_dump_json()))
                    return self._record(res, purpose, body)
                except (httpx.HTTPError, LLMError, KeyError, ValueError) as e:
                    err = f"{spec.name}: {type(e).__name__}: {e}"[:300]
                    outage = isinstance(e, (httpx.ConnectError, httpx.RemoteProtocolError)) or str(e).startswith("HTTP ")
                    self.log.append({"purpose": purpose, "model": spec.name, "error": err, "attempt": attempt})
                    if isinstance(e, (httpx.ConnectError, MalformedOutput)) or "daily request limit" in str(e):
                        break  # server down, limit used up or deterministic bad output: go straight to the other tier
                    if attempt < self.s.llm_retries:
                        self.usage.retries += 1
                        await asyncio.sleep(0.2 * 2 ** attempt)
        if self.s.llm_strict and outage:
            raise ModelOutage(err)
        if self.s.llm_provider == "openai":
            raise LLMError(err or "no model")
        res = self._offline(offline, "degraded-rules")
        res.degraded, res.error = True, err
        self.usage.degraded_calls += 1
        return self._record(res, purpose, body)

    async def health(self) -> dict:
        async with httpx.AsyncClient(timeout=3) as c:
            async def ask(m) -> dict:
                try:
                    r = await c.get(m.base_url.rstrip("/") + "/models", headers=self._headers())
                    if time.time() - _used_up.get((m.base_url, m.name), 0) < 3600:  # the server is up, but it refuses this model's questions
                        return {"model": m.name, "ok": False, "error": "daily request limit used up"}
                    return {"model": m.name, "ok": r.status_code == 200}
                except httpx.HTTPError as e:
                    return {"model": m.name, "ok": False, "error": type(e).__name__}
            found = await asyncio.gather(*(ask(m) for m in self.models.values()))  # together: with both down, one after the other doubles the wait
        return {"provider": self.s.llm_provider} | {t.value: r for t, r in zip(self.models, found)}

    # -- internals ------------------------------------------------------------
    def _headers(self) -> dict:
        return {"Authorization": f"Bearer {self.s.llm_api_key}"} if self.s.llm_api_key else {}

    async def _http(self, spec, body: dict, want_json: bool) -> LLMResult:
        payload = {"model": spec.name, **body}
        local = "127.0.0.1" in spec.base_url or "localhost" in spec.base_url
        if local:  # hybrid Qwen3 models: skip hidden reasoning. llama.cpp reads the first key, Ollama the second.
            payload |= {"chat_template_kwargs": {"enable_thinking": False}, "reasoning_effort": "none"}
        if "generativelanguage.googleapis.com" in spec.base_url:
            payload.pop("seed", None)  # Gemini refuses the whole request if it is present
        async with _turn(self.s.llm_local_parallel) if local else contextlib.nullcontext():  # the timeout starts when the turn does
            t0 = time.perf_counter()
            limit = max(self.s.llm_timeout_s, body.get("max_tokens", 0) / 4)  # a long answer needs longer: allow 4 tokens a second
            async with httpx.AsyncClient(timeout=limit, trust_env=not local) as c:
                r = await c.post(spec.base_url.rstrip("/") + "/chat/completions", json=payload, headers=self._headers())
            took = (time.perf_counter() - t0) * 1000
        if r.status_code >= 400:
            if r.status_code == 429 and "per day" in r.text.lower():
                _used_up[(spec.base_url, spec.name)] = time.time()
                raise LLMError("HTTP 429: the daily request limit (per day) of this model is used up")
            raise LLMError(f"HTTP {r.status_code}: {r.text[:200]}")
        _used_up.pop((spec.base_url, spec.name), None)
        try:
            j = r.json()
            text = re.sub(r"<think>.*?</think>", "", j["choices"][0]["message"]["content"] or "", flags=re.S).strip()
            u = j.get("usage") or {}
        except (LookupError, TypeError, AttributeError) as e:
            raise MalformedOutput("the reply is not a chat completion") from e
        data = None
        if want_json:
            try:
                data = fit(parse_json(text), body.get("response_format", {}).get("json_schema", {}).get("schema") or {"type": "object"})
            except ValueError as e:
                raise MalformedOutput(f"the reply does not follow the schema: {e}") from e
        return LLMResult(text=text, data=data, model=spec.name,
                         input_tokens=u.get("prompt_tokens", 0), output_tokens=u.get("completion_tokens", 0),
                         latency_ms=took)

    @staticmethod
    def _offline(value: Any, model: str) -> LLMResult:
        value = value() if callable(value) else value
        return LLMResult(text=value if isinstance(value, str) else json.dumps(value, ensure_ascii=False), data=value, model=model)

    def _record(self, r: LLMResult, purpose: str, body: dict) -> LLMResult:
        if r.cached:
            self.usage.cache_hits += 1
        self.usage.input_tokens += r.input_tokens
        self.usage.output_tokens += r.output_tokens
        if r.model not in self.usage.models:
            self.usage.models.append(r.model)
        self.log.append({"purpose": purpose, "model": r.model, "cached": r.cached, "degraded": r.degraded, "input_tokens": r.input_tokens,
                         "output_tokens": r.output_tokens, "latency_ms": round(r.latency_ms, 1), "input": body["messages"], "output": r.text})
        return r


_TYPES = {"object": dict, "array": list, "string": str, "integer": int, "number": (int, float), "boolean": bool, "null": type(None)}


def fit(v: Any, schema: dict) -> Any:
    """Not every server enforces the schema it is given. Keep the list items that follow it, drop the others, refuse the rest."""
    kinds = schema.get("type") or []
    kinds = [kinds] if isinstance(kinds, str) else kinds
    if kinds and not any(isinstance(v, _TYPES[k]) and not (isinstance(v, bool) and k in ("integer", "number")) for k in kinds):
        raise ValueError(f"expected {' or '.join(kinds)}")
    if "enum" in schema and v not in schema["enum"]:
        raise ValueError("value not allowed")
    if isinstance(v, dict):
        if missing := [k for k in schema.get("required", []) if k not in v]:
            raise ValueError(f"missing {', '.join(missing)}")
        props = schema.get("properties", {})
        return {k: fit(x, props[k]) if k in props else x for k, x in v.items()}
    if isinstance(v, list) and "items" in schema:
        good = []
        for x in v:
            with contextlib.suppress(ValueError):
                good.append(fit(x, schema["items"]))
        if v and not good:
            raise ValueError("no usable item")
        return good[:schema.get("maxItems")]
    return v


def parse_json(text: str) -> Any:
    """Strict first. If output was cut at the token limit, keep the complete items of the first list instead of discarding everything."""
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        try:
            return json.loads(m.group(0))
        except json.JSONDecodeError:
            pass
        for cut in [i for i, ch in enumerate(text) if ch == "}"][::-1]:
            try:
                return json.loads(text[text.index("{"):cut + 1] + "]}")
            except json.JSONDecodeError:
                continue
    raise MalformedOutput("no usable JSON in model output")
