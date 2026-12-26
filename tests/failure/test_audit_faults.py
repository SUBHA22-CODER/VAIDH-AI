"""Faults found in the engineering audit of 26 December 2026, below the web API. Each test failed before its fix. See docs/BUG_REPORT.md."""
import asyncio
import json as json_module
import threading

import httpx
import pytest

from tests.conftest import doc
from vaidh import facts
from vaidh.config import Settings
from vaidh.db.database import Database
from vaidh.llm.client import LLMClient
from vaidh.memory.store import MemoryStore
from vaidh.orchestrator.engine import Vaidh
from vaidh.policy import Gate
from vaidh.schemas.core import PlanStep
from vaidh.workflows.approvals import ActionService
from vaidh.workspace import ArtifactStore, DocumentStore

TASK = {"operation": "create_task", "matter": "M1", "title": "Call client", "owner": "lead", "due": "2031-05-01"}


@pytest.fixture
def bare(tmp_path):
    a = Vaidh(Settings(llm_provider="mock", llm_cache=False, state_dir=tmp_path), db=Database(tmp_path / "bare.sqlite"), load_index=False)
    a.db.insert("matters", {"id": "M1", "org": "X", "title": "One v Two", "status": "open"})
    yield a
    a.db.close()


def pending(app, lead, payload=TASK):
    app.docs.add(doc())
    r = app.actions.propose(Gate(app.db, lead), "call", "M1", payload, [{"document_id": "n1", "version": "v1"}])
    return r["action_id"], app.db.one("SELECT id FROM approvals WHERE action_id=?", (r["action_id"],))["id"]


# -- database -----------------------------------------------------------------
def test_a_rollback_in_one_thread_does_not_lose_another_threads_write(db):  # BUG-16
    started, go = threading.Event(), threading.Event()

    def other_reader():
        started.wait(5)
        db.set_state("kept", 1)
        go.set()
    t = threading.Thread(target=other_reader)
    t.start()
    with pytest.raises(RuntimeError):
        with db.tx():
            db.set_state("undone", 1)
            started.set()
            go.wait(0.5)
            raise RuntimeError("undo")
    t.join(5)
    assert db.get_state("undone") is None and db.get_state("kept") == 1


def test_two_programs_executing_one_action_leave_one_effect(tmp_path, lead):  # BUG-17
    a, b = Database(tmp_path / "x.sqlite"), Database(tmp_path / "x.sqlite")
    one, two = ActionService(a), ActionService(b)
    DocumentStore(a).add(doc())
    one.record_approval(lead, {"approval_id": "AP", "action_id": "AC", "intent_id": "call", "payload": TASK, "source_versions": [{"document_id": "n1", "version": "v1"}]})
    seen = []
    def meanwhile(_):
        one.before_write = None
        seen.append(two.execute(lead, "AC")["status"])
    one.before_write = meanwhile
    seen.append(one.execute(lead, "AC")["status"])
    assert seen == ["committed", "already_done"] and len(a.all("SELECT * FROM effects")) == 1
    a.close()
    b.close()


# -- workflow -----------------------------------------------------------------
async def test_a_crash_right_after_approval_does_not_lose_the_action(bare, lead, monkeypatch):  # BUG-18
    from vaidh.workflows.runner import WorkflowRunner
    aid, ap = pending(bare, lead)
    class Died(BaseException):
        pass
    async def die(self, wid):
        raise Died
    monkeypatch.setattr(WorkflowRunner, "run", die)
    real = WorkflowRunner.start
    def die_first(self, *a, **k):
        raise Died
    monkeypatch.setattr(WorkflowRunner, "start", die_first)
    with pytest.raises(Died):  # between the decision and the workflow: neither may be saved alone
        await bare.decide(lead, ap, True)
    assert bare.db.one("SELECT status FROM approvals WHERE id=?", (ap,))["status"] == "pending"
    monkeypatch.setattr(WorkflowRunner, "start", real)
    with pytest.raises(Died):
        await bare.decide(lead, ap, True)
    monkeypatch.undo()
    await bare.runner().resume_all()
    assert bare.actions.receipt(aid) and len(bare.db.all("SELECT * FROM effects")) == 1


async def test_one_broken_workflow_does_not_block_the_others(bare, lead):  # BUG-19
    bad, ap1 = pending(bare, lead, {"operation": "launch_rocket", "matter": "M1"})
    r = await bare.decide(lead, ap1, True)
    assert r["workflow_status"] == "FAILED" and not bare.db.all("SELECT * FROM effects")
    good, ap2 = pending(bare, lead)
    assert (await bare.decide(lead, ap2, True))["result"]["status"] == "committed"
    await bare.runner().resume_all()
    assert len(bare.db.all("SELECT * FROM effects")) == 1


def test_an_approval_that_names_an_unknown_source_is_not_enough(bare, lead):  # BUG-20
    bare.actions.record_approval(lead, {"approval_id": "AP", "action_id": "AC", "intent_id": "call", "payload": TASK, "source_versions": [{"document_id": "never-filed", "version": "v1"}]})
    r = bare.actions.execute(lead, "AC")
    assert r["status"] == "blocked" and "never-filed" in r["why"]


# -- documents ----------------------------------------------------------------
def test_an_older_version_that_arrives_late_does_not_become_current(bare, lead):  # BUG-21
    bare.docs.add(doc(v="v2", text="The hearing is on 9 May 2031."))
    r = bare.docs.add(doc(v="v1", text="The hearing is on 4 May 2031."))
    assert r["late"] and [d["version"] for d in bare.docs.list(Gate(bare.db, lead))] == ["v2"]
    assert bare.docs.read(Gate(bare.db, lead), "n1")["version"] == "v2"


async def test_a_late_old_notice_does_not_change_the_hearing(bare, lead):  # BUG-21
    for v, day in (("v2", 9), ("v1", 4)):
        await bare.ingest_events([doc(v=v, text=f"COURT NOTICE. The hearing is on {day} May 2031 at 10:00 AM.", kind="court_notice")], lead)
    assert bare.memory.get(Gate(bare.db, lead), "M1", "hearing").content == "2031-05-09"


def test_a_wildcard_in_a_document_id_touches_nothing_else(bare, lead):  # BUG-22
    g = Gate(bare.db, lead)
    art = ArtifactStore(bare.db)
    art.save(g, "brief", "M1", {"text": "x"}, ["petition_1:v1"], ["matter_shared"])
    assert art.mark_stale("%", "v1") == [] and art.mark_stale("petition-1", "v1") == [] and art.mark_stale("petitionX1", "v1") == []
    assert len(art.mark_stale("petition_1", "v1")) == 1


# -- facts --------------------------------------------------------------------
def test_dates_that_do_not_exist_are_ignored():  # BUG-11
    assert facts.dates("on 31 April 2026, 30 February 2026 and 2026-02-29") == [] and facts.dates("on 29 February 2028") == ["2028-02-29"]


def test_a_24_hour_time_is_read_and_a_missing_time_is_not_midnight(bare, lead):  # BUG-23
    assert facts.time_of_day("listed at 14:30 in Room 2") == "14:30:00" and facts.time_of_day("listed at 2:30 PM") == "14:30:00"
    assert facts.time_of_day("at 10:75 AM") is None and facts.time_of_day("at 25:10") is None
    from vaidh.orchestrator.engine import Run
    MemoryStore(bare.db).write(Gate(bare.db, lead), "M1", "hearing", "2031-05-09", source_doc_id="n1", source_version="v1", authority=5)
    bare.db.set_state("reminder_policy:M1", {"local_time": "10:00:00", "calendar_days_before_confirmed_hearing": 1, "owner": "lead"})
    run = Run(bare, lead, "x", {}, LLMClient(bare.s), "adversarial", "metadata", True)
    assert run.watcher.reminder(run.gate, "M1")["payload"]["hearing_at"] == "2031-05-09"


async def test_a_reminder_without_a_hearing_time_says_so(bare, lead):  # BUG-23
    await bare.ingest_events([doc(text="COURT NOTICE. The hearing is on 9 May 2031.", kind="court_notice")], lead)
    r = await bare.handle("Set a reminder at 10:00 AM one day before the hearing.", lead)
    assert "00:00" not in r.answer and "no time" in r.answer.lower(), r.answer


# -- orchestration ------------------------------------------------------------
async def test_a_failed_step_does_not_leave_others_running(bare, lead):  # BUG-24
    from vaidh.llm.client import BudgetExceeded
    from vaidh.orchestrator.engine import Run
    late = []
    async def stops(run):
        raise BudgetExceeded("limit")
    async def slow(run):
        await asyncio.sleep(0.05)
        late.append("finished")
        return {}
    bare._do_legal_research, bare._do_matter_facts = stops, slow
    run = Run(bare, lead, "x", {}, LLMClient(bare.s), "adversarial", "metadata", True)
    with pytest.raises(BudgetExceeded):
        await bare._execute(run, [PlanStep(id=c, capability=c) for c in ("legal_research", "matter_facts")], parallel=True)
    n = len(late)
    await asyncio.sleep(0.1)
    assert len(late) == n == 1


async def test_a_bug_in_one_specialist_keeps_the_other_results(bare, lead):  # BUG-25
    bare.docs.add(doc())
    async def broken(run):
        raise KeyError("internal detail")
    bare._do_legal_research = broken
    r = await bare.handle("Find judgments on coercion and compare both accounts in this matter.", lead)
    assert "legal research could not be completed" in r.answer and "internal detail" not in r.answer and r.sections["matter_facts"]["documents"]
    assert bare.db.one("SELECT status FROM requests WHERE id=?", (r.request_id,))["status"] == r.status


async def test_a_request_whose_every_step_failed_is_not_a_success(bare, lead):  # BUG-25
    async def broken(run):
        raise KeyError("x")
    bare._do_check_status = broken
    r = await bare.handle("Did the reminder get saved? We didn't get a confirmation.", lead)
    assert r.status == "failed"


async def test_a_blocked_answer_does_not_leave_the_secret_beside_it(bare, lead):  # BUG-26
    bare.docs.add(doc("z1", matter="M2", text="The private reference is M-SECRET-4471 for this file."))
    async def leaks(run):
        return {"answer": "See M-SECRET-4471.", "sources": []}
    bare._do_answer_question = leaks
    r = await bare.handle("What is the reference?", lead)
    assert r.status == "refused" and "4471" not in r.model_dump_json()
    assert "4471" not in bare.db.one("SELECT response_json FROM requests WHERE id=?", (r.request_id,))["response_json"]


# -- model replies ------------------------------------------------------------
@pytest.mark.parametrize("reply", [{"choices": []}, {}, [], {"choices": [{"message": {"content": ["x"]}}]}, {"choices": [{"message": {"content": "[1, 2]"}}]}, {"choices": [{"message": {"content": '"text"'}}]},
                                   {"choices": [{"message": {"content": '{"findings": [{"claim": 5}]}'}}]}, {"choices": [{"message": {"content": '{"findings": "none"}'}}]}, {"choices": [None]}, {"error": "busy"}])
async def test_a_strange_model_reply_becomes_a_marked_fallback(tmp_path, monkeypatch, reply):  # BUG-27
    from vaidh.investigation.extractor import FINDING_SCHEMA
    async def post(self, url, json=None, headers=None):
        return httpx.Response(200, json=reply)
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    c = LLMClient(Settings(llm_provider="auto", llm_cache=False, llm_retries=0, state_dir=tmp_path, fast_base_url="http://127.0.0.1:9/v1", reasoning_base_url="http://127.0.0.1:9/v1"))
    r = await c.chat("s", "u", schema=FINDING_SCHEMA, offline={"findings": []})
    assert r.data == {"findings": []}


async def test_complete_items_are_kept_when_one_item_is_broken(tmp_path, monkeypatch):  # BUG-27
    from vaidh.investigation.extractor import FINDING_SCHEMA
    good = {"claim": "A rule.", "ids": ["E1"], "stance": "supports"}
    async def post(self, url, json=None, headers=None):
        return httpx.Response(200, json={"choices": [{"message": {"content": json_module.dumps({"findings": [good, {"claim": "no ids"}, {**good, "stance": "maybe"}]})}}]})
    monkeypatch.setattr(httpx.AsyncClient, "post", post)
    r = await LLMClient(Settings(llm_provider="auto", llm_cache=False, state_dir=tmp_path, fast_base_url="http://127.0.0.1:9/v1")).chat("s", "u", schema=FINDING_SCHEMA, offline={"findings": []})
    assert r.data == {"findings": [good]} and not r.degraded


# -- setup and command line ---------------------------------------------------
def test_a_failed_library_build_keeps_the_old_library(tmp_path):  # BUG-28
    from vaidh.ingest import ingest_corpus
    old = tmp_path / "corpus.sqlite"
    old.write_bytes(b"the working library")
    with pytest.raises(FileNotFoundError):
        ingest_corpus(tmp_path / "wrong-folder", old)
    assert old.read_bytes() == b"the working library" and [p.name for p in tmp_path.iterdir()] == ["corpus.sqlite"]


@pytest.mark.parametrize("args", [["serve"], ["ingest", "--data-dir", "nowhere"], ["query", "hello there"], ["watch"], ["eval"]])
def test_commands_without_the_dataset_explain_what_is_missing(tmp_path, args):  # BUG-29
    import os
    import subprocess
    import sys

    from vaidh.config import ROOT
    env = {**os.environ, "PYTHONPATH": str(ROOT / "src"), "VAIDH_DATA_DIR": str(tmp_path / "none"), "VAIDH_STATE_DIR": str(tmp_path / "state"), "VAIDH_LLM_PROVIDER": "mock"}
    p = subprocess.run([sys.executable, "-m", "vaidh.cli.main", *args], env=env, cwd=tmp_path, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert p.returncode and "Traceback" not in p.stderr and ("dataset" in p.stderr or "vaidh ingest" in p.stderr), p.stderr[-600:]


def test_requests_do_not_pile_up_open_cache_files(tmp_path):  # BUG-30
    import gc
    import os
    if not os.path.isdir("/proc/self/fd"):
        pytest.skip("needs /proc")
    s = Settings(llm_provider="mock", llm_cache=True, state_dir=tmp_path)
    gc.collect()
    gc.disable()
    try:
        before = len(os.listdir("/proc/self/fd"))
        clients = [LLMClient(s) for _ in range(20)]
        assert len(os.listdir("/proc/self/fd")) - before <= 6, "one open file set per request"
        assert clients
    finally:
        gc.enable()



def test_a_replay_cannot_erase_the_applications_own_workspace(tmp_path, monkeypatch):  # BUG-06
    from vaidh.workflows import story
    s = Settings(llm_provider="mock", state_dir=tmp_path)
    s.workspace_db.write_bytes(b"my work")
    monkeypatch.setattr(story, "get_settings", lambda: s)
    with pytest.raises(SystemExit):
        story.StoryRunner(tmp_path)
    assert s.workspace_db.read_bytes() == b"my work"


def test_wrong_command_line_choices_are_named(capsys):  # BUG-29
    from vaidh.cli.main import main
    with pytest.raises(SystemExit):
        main(["optimize-prompts", "--prompt", "planner"])
    assert "claim_verifier" in capsys.readouterr().err


def test_many_readers_at_once_all_get_whole_rows(db):  # BUG-31
    from concurrent.futures import ThreadPoolExecutor
    for i in range(40):
        db.set_state(f"k{i}", {"n": i})
    def read(i):
        k = f"k{i % 40}"
        return db.get_state(k) == {"n": i % 40} and len(db.all("SELECT * FROM runtime_state WHERE key LIKE 'k%'")) == 40
    with ThreadPoolExecutor(8) as pool:
        assert all(pool.map(read, range(4000)))


def test_a_full_disk_saves_nothing_and_the_action_can_run_later(bare, lead):
    aid, ap = pending(bare, lead)
    bare.actions.decide(lead, ap, True)
    pages = bare.db.one("PRAGMA page_count")["page_count"]
    big = bare.actions
    def fill(_):
        bare.db.run(f"PRAGMA max_page_count={pages}")
        bare.db.run("PRAGMA cache_size=1")
        while True:  # use the free space inside the last pages
            bare.db.insert("audit_log", {"actor_id": "x", "event": "fill", "detail_json": "z" * 900})
    big.before_write = fill
    import sqlite3
    with pytest.raises(sqlite3.OperationalError, match="full"):
        big.execute(lead, aid)
    big.before_write = None
    assert not bare.db.all("SELECT * FROM effects") and not bare.actions.receipt(aid)
    bare.db.run("PRAGMA max_page_count=1000000")
    assert big.execute(lead, aid)["status"] == "committed" and len(bare.db.all("SELECT * FROM effects")) == 1
