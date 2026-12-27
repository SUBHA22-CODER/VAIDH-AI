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
