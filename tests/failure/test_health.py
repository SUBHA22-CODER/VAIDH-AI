"""BUG-F08 in docs/FRONTEND_BUG_REPORT.md."""
import asyncio

import httpx

from vaidh.llm.client import LLMClient


async def test_both_model_servers_are_checked_at_the_same_time(mock_settings, monkeypatch):
    at_once = [0, 0]  # now, most

    async def slow(self, url, **kw):
        at_once[0] += 1
        at_once[1] = max(at_once)
        await asyncio.sleep(0.05)
        at_once[0] -= 1
        raise httpx.ConnectError("down")
    monkeypatch.setattr(httpx.AsyncClient, "get", slow)
    h = await LLMClient(mock_settings).health()
    assert at_once[1] == 2
    assert list(h) == ["provider", "FAST_LOCAL", "REASONING"] and h["REASONING"] == {"model": mock_settings.reasoning_model, "ok": False, "error": "ConnectError"}


async def test_used_up_daily_limit_is_named(tmp_path, monkeypatch):
    import httpx
    import pytest

    from vaidh.config import Settings
    from vaidh.llm.client import LLMClient, LLMError, ModelOutage
    from vaidh.schemas.core import Tier

    async def post(self, *a, **k):
        return httpx.Response(429, text='[{"error": {"message": "' + "x" * 300 + ' Generate content requests per day limit exceeded"}}]')
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    with pytest.raises((LLMError, ModelOutage), match="daily request limit"):
        await (c := LLMClient(Settings(llm_provider="openai", llm_strict=True, llm_retries=0, llm_cache=False, state_dir=tmp_path))).chat("a", "b", tier=Tier.FAST, max_tokens=5)

    async def get(self, *a, **k):
        return httpx.Response(200, json={})
    monkeypatch.setattr(httpx.AsyncClient, "get", get)
    fast = (await c.health())[Tier.FAST.value]
    assert fast["ok"] is False and "limit" in fast["error"]  # the server answers, the model does not

    async def good(self, *a, **k):
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(httpx.AsyncClient, "post", good)
    await c.chat("a", "b", tier=Tier.FAST, max_tokens=5)
    assert (await c.health())[Tier.FAST.value]["ok"]
