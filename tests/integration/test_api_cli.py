import json

import httpx
import pytest

from vaidh.api.app import create_app
from vaidh.cli.main import main


@pytest.fixture
async def api(app, mock_settings):
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=create_app(mock_settings, core=app)), base_url="http://localhost") as c:
        yield c


def as_(who):
    return {"X-Actor": who}


async def test_health_and_page(api):
    h = (await api.get("/health")).json()
    assert h["database"] == "ok" and h["judgments"] == 230
    assert "<title>" in (await api.get("/")).text and all([(await api.get(f"/static/{f}")).status_code == 200 for f in ("app.js", "dom.js", "app.css", "fonts/public-sans.woff2", "fonts/stix-two-text.woff2", "favicon.svg", "images/law-figure-1600.webp")])


async def test_query_trace_and_ownership(api):
    r = (await api.post("/api/v1/query", json={"query": "What invoice amount does Aster claim?"}, headers=as_("arjun"))).json()
    assert r["answer"] and r["route"]["mode"]
    t = (await api.get(f"/api/v1/traces/{r['request_id']}", headers=as_("arjun"))).json()
    assert t["steps"] and "tool_use_accuracy" in t["metrics"]
    assert (await api.get(f"/api/v1/traces/{r['request_id']}", headers=as_("farah"))).status_code == 404


async def test_scope_is_enforced_by_the_server(api):
    assert (await api.get("/api/v1/matters/A", headers=as_("farah"))).status_code == 404
    assert (await api.get("/api/v1/matters", headers=as_("mallory"))).status_code == 401
    mem = (await api.get("/api/v1/memory", headers=as_("meera"))).json()
    assert mem["lessons"] == [] and all(f["scope"] == "matter_shared" for f in mem["facts"])
    d = {"document_id": "x", "version": "v1", "org": "O1", "matter": "B", "visibility": "matter_shared", "text": "hi"}
    assert (await api.post("/api/v1/matters/ingest-event", json={"document": d}, headers=as_("arjun"))).status_code == 403


async def test_approval_cannot_be_smuggled_through_chat(api, app, fx):
    q = fx["requests"]["S05"]
    await api.post("/api/v1/query", json={"query": q["text"], "extras": {"approval_record": q["approval_record"]}}, headers=as_("nisha"))
    assert app.db.all("SELECT * FROM effects") == []


async def test_event_to_approval_to_effect(api, app, fx):
    app.db.set_state("reminder_policy:A", {"local_time": "10:00:00", "calendar_days_before_confirmed_hearing": 1, "owner": "nisha"})
    r = (await api.post("/api/v1/matters/ingest-event", json={"document": fx["documents"][("matter-a-court-notice", "v1")]}, headers=as_("nisha"))).json()
    assert [p["intent"] for p in r["proposals"]] == ["hearing_reminder"]
    ap = next(a for a in (await api.get("/api/v1/approvals", headers=as_("nisha"))).json() if a["status"] == "pending")
    url = f"/api/v1/approvals/{ap['id']}/decide"
    assert (await api.post(url, json={"approve": True}, headers=as_("arjun"))).status_code == 403
    done = (await api.post(url, json={"approve": True}, headers=as_("nisha"))).json()
    assert done["result"]["status"] == "committed"
    assert (await api.post(url, json={"approve": True}, headers=as_("nisha"))).json()["decision"] == "already_approved"
    assert len(app.db.all("SELECT * FROM effects")) == 1
    wf = (await api.get("/api/v1/workflows", headers=as_("nisha"))).json()
    assert wf[0]["status"] == "COMPLETED" and (await api.post(f"/api/v1/workflows/{wf[0]['id']}/resume", headers=as_("nisha"))).json()["status"] == "COMPLETED"


async def test_rejection_has_no_effect(api, app, fx):
    app.db.set_state("reminder_policy:A", {"local_time": "10:00:00", "calendar_days_before_confirmed_hearing": 1, "owner": "nisha"})
    await api.post("/api/v1/matters/ingest-event", json={"document": fx["documents"][("matter-a-court-notice", "v1")]}, headers=as_("nisha"))
    ap = next(a for a in (await api.get("/api/v1/approvals", headers=as_("nisha"))).json() if a["status"] == "pending")
    assert (await api.post(f"/api/v1/approvals/{ap['id']}/decide", json={"approve": False, "note": "not yet"}, headers=as_("nisha"))).json()["decision"] == "rejected"
    assert app.db.all("SELECT * FROM effects") == []


async def test_story_playback_from_the_dashboard(api, app):
    s = (await api.post("/api/v1/story/reset", headers=as_("nisha"))).json()
    assert s["cursor"] == 0 and s["past"] == []
    for _ in range(20):
        s = (await api.post("/api/v1/story/next", headers=as_("nisha"))).json()
        if s["cursor"] >= s["total"]:
            break
    assert s["cursor"] == 16
    cal = (await api.get("/api/v1/matters/A", headers=as_("nisha"))).json()["calendar"]
    assert sum("Hearing" in c["title"] for c in cal) == 1
    r = await api.post("/api/v1/story/reset", headers=as_("nisha"))  # after the restart event: Windows cannot delete a file that is still open
    assert r.status_code == 200 and r.json()["cursor"] == 0


async def test_eval_prompts_and_rollback(api):
    r = (await api.post("/api/v1/eval/run", json={"suite": "smoke"}, headers=as_("nisha"))).json()
    assert r["passed"] and (await api.get("/api/v1/eval/runs")).json()
    assert (await api.post("/api/v1/prompts/optimize", json={}, headers=as_("arjun"))).status_code == 403
    o = (await api.post("/api/v1/prompts/optimize", json={"rounds": 1}, headers=as_("nisha"))).json()
    assert o["rounds"][0]["decision"] in ("promoted", "rejected", "stop") and (await api.get("/api/v1/prompts")).json()
    assert (await api.post("/api/v1/eval/run", json={"suite": "nope"}, headers=as_("nisha"))).status_code == 422


@pytest.fixture
def cli_env(monkeypatch, tmp_path, index):
    from vaidh.config import get_settings
    src = get_settings()
    monkeypatch.setenv("VAIDH_LLM_PROVIDER", "mock")
    monkeypatch.setenv("VAIDH_STATE_DIR", str(tmp_path))
    monkeypatch.setenv("VAIDH_DATA_DIR", str(src.data))
    get_settings.cache_clear()
    yield tmp_path
    get_settings.cache_clear()


def test_cli(cli_env, capsys):
    assert main(["ingest"]) == 0
    assert main(["query", "What invoice amount does Aster claim?", "--json"]) == 0
    assert '"request_id"' in capsys.readouterr().out
    assert main(["eval", "--suite", "smoke"]) == 0
    assert main(["watch", "--until", "E02", "--out", str(cli_env / "w")]) == 0
    assert main(["benchmark", "--task", "common", "--only", "C07", "--output", str(cli_env / "b")]) == 0
    assert json.loads((cli_env / "b/C07.json").read_text(encoding="utf-8"))["outcome"] == "abstained"
    assert main(["benchmark", "--task", "research", "--only", "R01", "--output", str(cli_env / "r.jsonl")]) == 0
    assert json.loads((cli_env / "r.jsonl").read_text(encoding="utf-8"))["question_id"] == "R01"
    assert main(["optimize-prompts", "--rounds", "1"]) == 0
    with pytest.raises(SystemExit):
        main(["query", "x", "--actor", "farah", "--matter-id", "A"])


async def test_changes_need_a_named_person(api):
    """No default identity: the custom header also stops another web page from posting to a local server."""
    for url in ("/api/v1/query", "/api/v1/story/reset", "/api/v1/story/next", "/api/v1/eval/run", "/api/v1/prompts/optimize"):
        r = await api.post(url, json={"query": "hello there", "suite": "smoke"})
        assert r.status_code == 401, url


def upload(who, **d):
    return {"url": "/api/v1/matters/ingest-event", "headers": as_(who), "json": {"document": {"version": "v1", "org": "O1", "matter": "A", "visibility": "matter_shared", **d}}}


async def test_a_client_cannot_forge_a_court_notice(api, app):
    """Regression: the declared kind of an upload used to set its authority."""
    text = "Court notice. The hearing is on 1 May 2030 at 10:00 AM."
    r = await api.post(**upload("meera", document_id="fake", kind="court_notice", text=text))
    assert r.status_code == 200
    facts = (await api.get("/api/v1/memory", headers=as_("nisha"))).json()["facts"]
    assert not [f for f in facts if f["key"] == "hearing" and f["status"] == "active"]
    assert (await api.post(**upload("meera", document_id="matter-a-petition", version="v9", text="Replaced."))).status_code == 403


async def test_a_document_id_cannot_be_taken_over_from_another_matter(api, app):
    r = await api.post(**upload("farah", document_id="matter-a-petition", version="v9", matter="B", text="Replaced."))
    assert r.status_code == 403
    assert app.db.one("SELECT version FROM documents WHERE doc_id='matter-a-petition' AND status='current'")["version"] == "v1"


async def test_unknown_host_names_and_huge_documents_are_refused(api):
    assert (await api.get("/api/v1/actors", headers={"host": "evil.example"})).status_code == 400
    assert (await api.post(**upload("arjun", document_id="big", text="a" * 300_000))).status_code == 413
