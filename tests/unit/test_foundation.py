import json
import sqlite3

import httpx
import pytest
from pydantic import ValidationError

from tests.conftest import doc
from vaidh import facts
from vaidh.config import ROOT, Settings
from vaidh.llm.client import BudgetExceeded, LLMClient, MalformedOutput, parse_json
from vaidh.policy import Gate
from vaidh.schemas.core import Actor, Tier
from vaidh.workspace import DocumentStore


def test_schema_validation():
    with pytest.raises(ValidationError):
        Actor(actor_id="x")
    assert Actor(actor_id="x", org="o", allowed_matters=[]).may_approve is False


def test_transaction_rolls_back(db):
    with pytest.raises(RuntimeError):
        with db.tx():
            db.set_state("a", 1)
            raise RuntimeError
    assert db.get_state("a") is None


def test_audit_log_is_append_only(db):
    db.audit("me", "event", {"x": 1})
    for sql in ("UPDATE audit_log SET event='y'", "DELETE FROM audit_log"):
        with pytest.raises(sqlite3.DatabaseError):
            db.run(sql)


def test_full_text_search_respects_access(db, lead, other):
    s = DocumentStore(db)
    s.add(doc(text="Payment ledger for the turbine order."))
    assert [h["doc_id"] for h in s.search(Gate(db, lead), "turbine payment")] == ["n1"]
    assert s.search(Gate(db, other), "turbine payment") == []


def test_dates_times_amounts():
    assert facts.dates("on 20 April 2026, then April 23") == ["2026-04-20", "2026-04-23"]
    assert facts.time_of_day("at 11:00 AM") == "11:00:00" and facts.time_of_day("2 pm") == "14:00:00"
    assert facts.amounts("INR 480,000 and Rs. 500") == [480000, 500]


def test_grounding_rejects_values_not_in_source():
    assert facts.grounded_value("INR 80,000", "received only INR 80,000")
    assert not facts.grounded_value("INR 90,000", "received only INR 80,000")
    assert not facts.grounded_value("N/A", "received only INR 80,000")


def test_truncated_json_is_salvaged_and_garbage_is_not():
    assert parse_json('{"a":[{"x":1},{"x":2},{"x":') == {"a": [{"x": 1}, {"x": 2}]}
    with pytest.raises(MalformedOutput):
        parse_json("no json here")


def _settings(tmp_path, **kw):
    kw = {"llm_provider": "auto", **kw}  # these tests need the real client, whatever the computer's own setting is
    return Settings(state_dir=tmp_path, llm_cache=False, llm_retries=0, fast_base_url="http://127.0.0.1:9/v1", reasoning_base_url="http://127.0.0.1:9/v1", **kw)


async def test_unreachable_model_falls_back_and_says_so(tmp_path):
    c = LLMClient(_settings(tmp_path))
    r = await c.chat("s", "u", schema={"type": "object"}, offline={"ok": 1})
    assert r.degraded and r.data == {"ok": 1} and c.usage.degraded_calls == 1 and c.usage.model_calls == 2


async def test_model_timeout_falls_back_to_the_other_tier(tmp_path, monkeypatch):
    c = LLMClient(_settings(tmp_path))
    real = c._http

    async def fake(spec, body, want):
        if spec.tier == Tier.REASONING:
            raise httpx.ReadTimeout("slow")
        from vaidh.llm.client import LLMResult
        return LLMResult(text="hi", model=spec.name)
    monkeypatch.setattr(c, "_http", fake)
    r = await c.chat("s", "u", tier=Tier.REASONING, offline="x")
    assert r.text == "hi" and r.fallback_from == c.models[Tier.REASONING].name and not r.degraded and real


async def test_model_budget_is_hard(tmp_path):
    with pytest.raises(BudgetExceeded):
        await LLMClient(_settings(tmp_path), max_calls=0).chat("s", "u", offline="x")


def test_evaluation_only_files_are_never_referenced():
    names = ["expec" + "ted.json", "reference_" + "evidence"]
    hits = [str(p) for d in ("src", "tests", "scripts", "experiments", "configs") for p in (ROOT / d).rglob("*") if p.suffix in (".py", ".json", ".yaml", ".js", ".sql", ".html") and any(n in p.read_text(errors="ignore", encoding="utf-8") for n in names)]
    assert hits == []


def test_no_unfinished_code_or_secrets():
    import re
    for p in (ROOT / "src").rglob("*.py"):
        t = p.read_text(encoding="utf-8")
        assert not re.search(r"\bTODO\b|\bFIXME\b|NotImplementedError|sk-[A-Za-z0-9]{16}", t), p
    assert json.dumps(1)


async def test_strict_mode_stops_on_an_outage_and_never_swaps_models(mock_settings):
    """Regression: a dead model server once produced rows labelled as measurements."""
    import httpx

    from vaidh.llm.client import LLMClient, MalformedOutput, ModelOutage
    from vaidh.schemas.core import Tier
    s = mock_settings.model_copy(update={"llm_provider": "auto", "llm_strict": True})
    used = []

    def client(exc):
        c = LLMClient(s, use_cache=False)

        async def http(spec, body, want_json):
            used.append(spec.name)
            raise exc
        c._http = http
        return c
    with pytest.raises(ModelOutage):
        await client(httpx.ConnectError("down")).chat("s", "u", tier=Tier.REASONING, offline={"x": 1})
    assert used == [s.reasoning_model]
    r = await client(MalformedOutput("bad json")).chat("s", "u", tier=Tier.REASONING, offline={"x": 1})
    assert r.degraded  # a bad answer is the model's failure and stays visible as one


async def test_local_models_take_turns_on_one_computer(tmp_path, monkeypatch):
    """Regression: two local servers computing at once slowed each other so much that calls timed out."""
    import asyncio
    active, peak = 0, 0

    async def post(self, url, json=None, headers=None):
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        await asyncio.sleep(0.02)
        active -= 1
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)

    async def both(**kw):
        nonlocal peak
        peak = 0
        a, b = LLMClient(_settings(tmp_path, **kw)), LLMClient(_settings(tmp_path, **kw))  # two requests, one computer
        await asyncio.gather(a.chat("s", "u", tier=Tier.FAST), b.chat("s", "u", tier=Tier.REASONING))
        return peak
    assert await both() == 1
    assert await both(llm_local_parallel=2) == 2


def test_text_files_always_name_their_encoding():
    """Windows does not default to UTF-8: a curly quote is misread and a rupee sign stops the program."""
    import ast
    bad = []
    for p in (ROOT / "src").rglob("*.py"):
        for n in ast.walk(ast.parse(p.read_text(encoding="utf-8"))):
            name = getattr(n.func, "attr", getattr(n.func, "id", "")) if isinstance(n, ast.Call) else ""
            if name in ("read_text", "write_text", "open") and not any(k.arg == "encoding" for k in n.keywords):
                bad.append(f"{p.name}:{n.lineno}")
    assert bad == []


def test_command_line_prints_any_character_on_a_windows_code_page():
    import os
    import subprocess
    import sys
    code = "import vaidh.cli.main as m; m.cmd_ingest = lambda a: m.show({'fee': '\\u20b9480,000'}) or 0; m.main(['ingest'])"
    p = subprocess.run([sys.executable, "-c", code], capture_output=True, env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONPATH": str(ROOT / "src")})
    assert p.returncode == 0 and "\u20b9480,000" in p.stdout.decode("utf-8"), p.stderr.decode(errors="replace")[-300:]


@pytest.mark.parametrize("url,seeded", [("http://127.0.0.1:8081/v1", True), ("https://generativelanguage.googleapis.com/v1beta/openai", False)])
async def test_seed_is_left_out_only_for_gemini_which_refuses_it(tmp_path, monkeypatch, url, seeded):
    import httpx
    sent = {}

    async def post(self, target, json=None, headers=None):
        sent.update(json)
        return httpx.Response(200, json={"choices": [{"message": {"content": "ok"}}]})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    s = Settings(llm_provider="openai", llm_cache=False, state_dir=tmp_path, fast_base_url=url, reasoning_base_url=url)
    assert (await LLMClient(s).chat("s", "u")).text == "ok" and ("seed" in sent) is seeded
