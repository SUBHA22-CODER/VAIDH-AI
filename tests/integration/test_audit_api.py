"""Faults found in the engineering audit of 26 December 2026, through the web API. Each test failed before its fix. See docs/BUG_REPORT.md."""
import json

import httpx
import pytest

from vaidh.api.app import create_app
from vaidh.config import Settings
from vaidh.llm.client import LLMClient
from vaidh.policy import Gate
from vaidh.workflows.tools import WriteTimeout

ASK = "/api/v1/query"
ADD = "/api/v1/matters/ingest-event"


def as_(who):
    return {"X-Actor": who}


def paper(i="audit-doc", v="v1", text="A short note about the payment.", matter="A", vis="matter_shared", **kw):
    return {"document_id": i, "version": v, "org": "O1", "matter": matter, "visibility": vis, "text": text, **kw}


@pytest.fixture
async def api(app, mock_settings):
    """Like a real server: a crash is a 500 reply, not an exception in the test."""
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(mock_settings, core=app), raise_app_exceptions=False), base_url="http://localhost") as c:
        yield c


@pytest.mark.parametrize("change", [{"text": None}, {"text": 7}, {"document_id": {"a": 1}}, {"document_id": ""}, {"document_id": "a:b"}, {"document_id": "%"}, {"version": None}, {"version": 2}, {"visibility": ["matter_shared"]},
                                    {"visibility": "nonsense"}, {"kind": 5}, {"text": "bad \ud800 character"}])
async def test_a_malformed_document_is_refused_and_not_a_crash(api, app, change):  # BUG-01
    before = app.db.one("SELECT COUNT(*) n FROM documents")["n"]
    r = await api.post(ADD, content=json.dumps({"document": paper() | change}), headers=as_("nisha") | {"Content-Type": "application/json"})
    assert r.status_code in (403, 422), r.text
    assert app.db.one("SELECT COUNT(*) n FROM documents")["n"] == before


@pytest.mark.parametrize("body", [{"query": "Does the passage support this claim?", "extras": {"cited_evidence": 5}}, {"query": "Does the passage support this claim?", "extras": {"cited_evidence": [{"document_id": "x"}]}},
                                  {"query": "Does the passage support this claim?", "extras": {"cited_evidence": [{"document_id": "x", "start": "a", "end": None}]}},
                                  {"query": "Remind Nisha", "extras": {"reminder_timing_policy": {"local_time": "10:00:00"}}}, {"query": "Remind Nisha", "extras": {"reminder_timing_policy": "tomorrow"}},
                                  {"query": "Remind Nisha", "extras": {"reminder_timing_policy": {"local_time": "99", "calendar_days_before_confirmed_hearing": 10 ** 12}}},
                                  {"query": "research", "extras": {"research_question": ["a"]}}, {"query": "    "}, {"query": "bad \ud800 character"}])
async def test_a_malformed_question_is_refused_and_not_a_crash(api, body):  # BUG-02
    r = await api.post(ASK, content=json.dumps(body), headers=as_("arjun") | {"Content-Type": "application/json"})
    assert r.status_code == 422, r.text


@pytest.mark.parametrize("q", ["?. research judgments", "?? case law ??", "क्या न्यायालय ने कहा? research", "research \" OR 1=1 -- * NEAR( judgments", "judgment " * 400])
async def test_odd_research_questions_get_an_answer(api, q):  # BUG-03
    for person in ("arjun", "farah"):  # Farah's matter has no research question on file, so her own words are used
        r = await api.post(ASK, json={"query": q}, headers=as_(person))
        assert r.status_code == 200 and r.json()["answer"], r.text


async def test_playing_the_story_never_shows_another_persons_answer(api):  # BUG-04
    r = await api.post("/api/v1/story/next", headers=as_("farah"))  # event 1 is Nisha's question about matter A
    out = r.json()["result"]
    assert r.status_code == 200 and "response" not in out and "Aster" not in r.text and out["hidden"]
    assert "response" not in (await api.post("/api/v1/story/next", headers=as_("meera"))).json()["result"]


async def test_the_person_who_asked_still_sees_the_story_answer(api):
    out = (await api.post("/api/v1/story/next", headers=as_("nisha"))).json()["result"]
    assert "Aster" in out["response"]["answer"]


async def test_a_client_cannot_wipe_the_workspace(api, app):  # BUG-05
    assert (await api.post("/api/v1/story/reset", headers=as_("meera"))).status_code == 403
    assert app.db.one("SELECT COUNT(*) n FROM documents")["n"] > 0


async def test_starting_over_keeps_a_backup_copy(api, app):  # BUG-06
    from pathlib import Path
    copy = Path(app.db.path + ".backup")
    copy.write_text("mine", encoding="utf-8")
    assert (await api.post("/api/v1/story/reset", headers=as_("nisha"))).status_code == 200
    assert copy.read_text(encoding="utf-8") == "mine"


async def test_a_story_fault_does_not_hit_a_later_write(api, app, fx, monkeypatch):  # BUG-07
    n = next(i for i, e in enumerate(fx["events"]) if e["event_id"] == "E09")
    app.db.set_state("ui_cursor", n)
    real = app.handle
    async def no_write(text, actor, **kw):
        return await real("What invoice amount does Aster claim?", actor, llm=kw["llm"])
    monkeypatch.setattr(app, "handle", no_write)
    assert (await api.post("/api/v1/story/next", headers=as_("nisha"))).status_code == 200
    assert app.actions.after_commit is None and app.actions.before_write is None


async def test_a_dead_model_server_is_explained_and_the_request_is_closed(app, tmp_path):  # BUG-08
    s = Settings(llm_provider="openai", llm_cache=False, llm_retries=0, data_dir=app.s.data, state_dir=tmp_path, fast_base_url="http://127.0.0.1:9/v1", reasoning_base_url="http://127.0.0.1:9/v1")
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(s, core=app, llm_factory=lambda n: LLMClient(s)), raise_app_exceptions=False), base_url="http://localhost") as c:
        r = await c.post(ASK, json={"query": "Compare the authorities on coercion and voluntary settlement, and prepare a brief."}, headers=as_("arjun"))
        assert r.status_code == 503 and "model" in r.json()["detail"].lower()
        assert (await c.get("/api/v1/requests", headers=as_("arjun"))).json()[0]["status"] == "failed"
        r = await c.post(ADD, json={"document": paper(text="A long letter. " * 80), "policy": "proactive"}, headers=as_("nisha"))
        assert r.status_code == 503 and "saved" in r.json()["detail"]


async def test_nobody_can_replace_a_document_they_may_not_read(api, app):  # BUG-09
    assert (await api.post(ADD, json={"document": paper("private-memo", vis="lawyer_private")}, headers=as_("nisha"))).status_code == 200
    assert (await api.post(ADD, json={"document": paper("private-memo", "v2", "Replaced.")}, headers=as_("arjun"))).status_code == 403
    assert app.db.one("SELECT status FROM documents WHERE doc_id='private-memo' AND version='v1'")["status"] == "current"


async def test_the_same_version_with_other_words_is_reported(api):  # BUG-10
    assert (await api.post(ADD, json={"document": paper()}, headers=as_("nisha"))).status_code == 200
    assert (await api.post(ADD, json={"document": paper()}, headers=as_("nisha"))).json()["arrivals"][0]["duplicate"]
    r = await api.post(ADD, json={"document": paper(text="Different words.")}, headers=as_("nisha"))
    assert r.status_code == 409 and "version" in r.json()["detail"]


async def test_an_impossible_date_is_not_a_hearing_date(api, app):  # BUG-11
    app.db.set_state("reminder_policy:A", {"local_time": "10:00:00", "calendar_days_before_confirmed_hearing": 1, "owner": "nisha"})
    r = await api.post(ADD, json={"document": paper("notice-x", text="COURT NOTICE\n\nThe hearing is listed on 31 April 2026 at 10:30 AM in Room 4B.", kind="court_notice")}, headers=as_("nisha"))
    assert r.status_code == 200, r.text
    assert not app.db.all("SELECT * FROM memories WHERE key='hearing'")


async def test_unknown_choices_are_refused(api):  # BUG-12
    assert (await api.post(ADD, json={"document": paper(), "policy": "whatever"}, headers=as_("nisha"))).status_code == 422
    assert (await api.post("/api/v1/story/next?policy=whatever", headers=as_("nisha"))).status_code == 422
    assert (await api.post(ASK, json={"query": "research judgments", "research_strategy": "whatever"}, headers=as_("nisha"))).status_code == 422
    assert (await api.post("/api/v1/prompts/optimize", json={"prompt": "planner"}, headers=as_("nisha"))).status_code == 422


async def test_a_huge_request_is_stopped_before_it_is_read(api):  # BUG-13
    async def flood():
        for _ in range(64):
            yield b" " * 65536
    r = await api.post(ASK, content=flood(), headers=as_("arjun") | {"Content-Type": "application/json"})
    assert r.status_code == 413


async def test_pages_carry_protective_headers(api):  # BUG-14
    h = (await api.get("/")).headers
    assert "script-src 'self'" in h["content-security-policy"] and "frame-ancestors 'none'" in h["content-security-policy"] and h["x-content-type-options"] == "nosniff"


async def test_an_unexpected_fault_is_a_short_message_without_internals(api, app, monkeypatch):  # BUG-15
    async def broken(*a, **k):
        raise RuntimeError("secret path /home/x/workspace.sqlite")
    monkeypatch.setattr(app, "handle", broken)
    r = await api.post(ASK, json={"query": "What is the invoice amount?"}, headers=as_("arjun"))
    assert r.status_code == 500 and r.json()["detail"] and "secret" not in r.text


async def test_story_document_names_are_limited_to_the_reader(api):  # BUG-04
    for _ in range(2):
        await api.post("/api/v1/story/next", headers=as_("nisha"))
    assert "matter-a" in (await api.get("/api/v1/story", headers=as_("nisha"))).text
    assert "matter-a" not in (await api.get("/api/v1/story", headers=as_("farah"))).text


async def test_a_lost_reply_leaves_work_that_can_be_finished(api, app, fx):
    app.db.set_state("reminder_policy:A", {"local_time": "10:00:00", "calendar_days_before_confirmed_hearing": 1, "owner": "nisha"})
    await api.post(ADD, json={"document": fx["documents"][("matter-a-court-notice", "v1")]}, headers=as_("nisha"))
    ap = next(a for a in (await api.get("/api/v1/approvals", headers=as_("nisha"))).json() if a["status"] == "pending")
    def lost(_):
        app.actions.after_commit = None
        raise WriteTimeout("no answer")
    app.actions.after_commit = lost
    r = (await api.post(f"/api/v1/approvals/{ap['id']}/decide", json={"approve": True}, headers=as_("nisha"))).json()
    done = (await api.post(f"/api/v1/workflows/{r['workflow']}/resume", headers=as_("nisha"))).json()
    assert done["status"] == "COMPLETED" and len(app.db.all("SELECT * FROM effects")) == 1


async def test_the_steps_behind_a_blocked_answer_are_not_shown(api, app):  # BUG-26
    async def leaks(run):
        run.tracer.event("x", "y", None, {"found": "M-SECRET-4471"})
        return {"answer": "See M-SECRET-4471.", "sources": []}
    await api.post(ADD, json={"document": paper("memo-b", matter="B", text="The private reference is M-SECRET-4471 for this file.")}, headers=as_("farah"))
    app._do_answer_question = leaks
    r = (await api.post(ASK, json={"query": "What is the reference?"}, headers=as_("arjun"))).json()
    assert r["status"] == "refused" and "4471" not in json.dumps(r)
    assert "4471" not in (await api.get(f"/api/v1/traces/{r['request_id']}", headers=as_("arjun"))).text


async def test_starting_the_server_finishes_interrupted_work(app, mock_settings, people):  # BUG-18
    p = {"operation": "create_task", "matter": "A", "title": "Call client", "owner": "nisha", "due": "2026-05-01"}
    app.actions.propose(Gate(app.db, people["nisha"]), "call", "A", p, [{"document_id": "matter-a-petition", "version": "v1"}])
    def lost(_):
        raise WriteTimeout("no answer")
    app.actions.after_commit = lost
    r = await app.decide(people["nisha"], app.db.one("SELECT id FROM approvals")["id"], True)
    assert r["workflow_status"] == "RUNNING"
    app.actions.after_commit = None
    server = create_app(mock_settings, core=app)
    async with server.router.lifespan_context(server):
        assert app.db.one("SELECT status FROM workflows")["status"] == "COMPLETED" and len(app.db.all("SELECT * FROM effects")) == 1


async def test_eight_identical_approvals_at_once_save_one_effect(api, app, fx):
    import asyncio
    app.db.set_state("reminder_policy:A", {"local_time": "10:00:00", "calendar_days_before_confirmed_hearing": 1, "owner": "nisha"})
    await api.post(ADD, json={"document": fx["documents"][("matter-a-court-notice", "v1")]}, headers=as_("nisha"))
    ap = next(a for a in (await api.get("/api/v1/approvals", headers=as_("nisha"))).json() if a["status"] == "pending")
    rs = await asyncio.gather(*(api.post(f"/api/v1/approvals/{ap['id']}/decide", json={"approve": True}, headers=as_("nisha")) for _ in range(8)))
    assert [r.json()["decision"] for r in rs].count("approved") == 1 and all(r.status_code == 200 for r in rs)
    assert len(app.db.all("SELECT * FROM effects")) == 1


async def test_a_client_cannot_move_or_cancel_the_teams_reminder(api, app, fx):  # BUG-33
    app.db.set_state("reminder_policy:A", team := {"local_time": "10:00:00", "calendar_days_before_confirmed_hearing": 1, "owner": "nisha"})
    await api.post(ADD, json={"document": fx["documents"][("matter-a-court-notice", "v1")]}, headers=as_("nisha"))
    before = app.db.all("SELECT id,status,payload_json FROM actions")
    r = await api.post(ASK, json={"query": "Set a reminder at 6:00 PM on the day of the hearing.", "extras": {"reminder_timing_policy": {"local_time": "18:00:00", "calendar_days_before_confirmed_hearing": 0}}}, headers=as_("meera"))
    assert r.status_code == 200 and "team" in r.json()["answer"]
    assert app.db.get_state("reminder_policy:A") == team and app.db.all("SELECT id,status,payload_json FROM actions") == before


@pytest.mark.parametrize("path", ["prompts", "eval/runs", "story", "matters", "memory", "approvals", "requests", "workflows"])
async def test_every_reading_route_asks_who_is_reading(api, path):  # BUG-04
    assert (await api.get(f"/api/v1/{path}")).status_code == 401
