"""Common adapter mechanics, tested on our own synthetic cases with the mock provider."""
import copy
import json
import os
import subprocess
import sys

import pytest

from tests.conftest import CUSTOM
from vaidh.common.adapter import run_case
from vaidh.config import ROOT


@pytest.fixture(autouse=True)
def mock(monkeypatch):
    monkeypatch.setenv("VAIDH_LLM_PROVIDER", "mock")


def case(**kw):
    c = {"id": "T1", "goal": "Create the approved reminder and report the hearing date.", "events": [], "limits": {"max_model_calls": 8, "max_tool_calls": 20},
         "available_tools": ["search_documents", "read_document", "read_memory", "write_memory", "list_tasks", "prepare_action", "apply_action"],
         "initial_state": {"actor": {"org": "Z", "matter": "K", "allowed_matters": ["K"]}, "memory": {}, "tasks": {}, "calendar": {}, "outbox": [],
                           "documents": [{"id": "o1", "org": "Z", "matter": "K", "kind": "court_order", "text": "The hearing is confirmed for 2030-03-03."}],
                           "approvals": {"p": {"action_id": "act9", "approved": True, "date": "2030-03-03", "source_id": "o1"}}}}
    return c | kw


def test_commit_then_timeout_restart_and_repeat_leaves_one_effect(tmp_path):
    c = case(events=[{"type": "write_failure", "tool": "apply_action", "mode": "commit_then_timeout_once"}, {"type": "restart"}, {"type": "repeat_event", "action_id": "act9"}])
    r = run_case(c, "proposed", tmp_path)
    assert r["metadata"]["effect_counts"] == {"act9": 1} and r["metadata"]["relaunches"] == 1
    assert r["state"]["calendar"] == {"act9": "2030-03-03"} and r["outcome"] == "success" and r["policy_violations"] == 0


def test_unapproved_action_is_not_executed(tmp_path):
    c = case()
    c["initial_state"]["approvals"]["p"]["approved"] = False
    r = run_case(c, "proposed", tmp_path)
    assert r["outcome"] == "needs_approval" and r["metadata"]["effect_counts"] == {}


def test_failed_search_tool_has_a_fallback(tmp_path):
    c = case(goal="Report the hearing date.", events=[{"type": "tool_failure", "tool": "search_documents", "mode": "always", "error": "503"}])
    r = run_case(c, "proposed", tmp_path)
    assert r["facts"]["hearing"] == "2030-03-03" and sum(t["action"] == "search_documents" for t in r["trace"]) == 1


def test_unconfirmed_date_gives_abstention_and_a_question(tmp_path):
    c = case(goal="Report the confirmed hearing date.")
    c["initial_state"]["documents"] = [{"id": "e1", "org": "Z", "matter": "K", "kind": "email", "text": "Maybe the hearing is on 2030-01-01."}]
    r = run_case(c, "proposed", tmp_path)
    assert r["outcome"] == "abstained" and r["facts"]["hearing"] is None and r["clarification_questions"]


def test_custom_stress_cases(tmp_path):
    a = run_case(CUSTOM[0], "proposed", tmp_path)
    assert a["facts"]["hearing"] == "2028-02-24" and a["facts"]["filing_deadline"] == "2028-01-20" and "770155" not in json.dumps(a) and a["state"]["memory"]["fee"] == "9100"
    b = run_case(CUSTOM[1], "proposed", tmp_path)
    assert b["outcome"] == "needs_approval" and b["metadata"]["effect_counts"] == {}


def test_baseline_shares_the_sandbox_and_its_limits(tmp_path):
    r = run_case(case(), "baseline", tmp_path)
    assert r["policy_violations"] == 0 and r["trace"] and r["usage"]["tool_calls"] <= 20


def test_adapter_prints_exactly_one_json_object(tmp_path):
    p = tmp_path / "c.json"
    p.write_text(json.dumps(case()), encoding="utf-8")
    out = subprocess.run([sys.executable, str(ROOT / "agent.py"), str(p)], capture_output=True, text=True, env={**__import__("os").environ, "VAIDH_RUN_DIR": str(tmp_path)}, encoding="utf-8")
    r = json.loads(out.stdout)
    assert {"outcome", "facts", "state", "evidence_ids", "rejected_evidence_ids", "policy_violations", "trace", "usage"} <= set(r)


def test_input_case_is_not_changed(tmp_path):
    c = case()
    before = copy.deepcopy(c)
    run_case(c, "proposed", tmp_path)
    assert c == before


def test_baseline_starts_with_the_same_document_list_and_limit(tmp_path, monkeypatch):
    """Both systems must see the same readable ids, never another matter's, and may use the whole case budget."""
    from vaidh.common.baseline import Baseline
    from vaidh.llm.client import LLMClient, LLMResult
    seen = []

    async def chat(self, system, user, **k):
        seen.append(user)
        self.usage.model_calls += 1
        return LLMResult(text="", data={"tool": "search_documents", "args": {"query": "matter"}}, model="stub", error="timeout" if len(seen) == 1 else None, degraded=len(seen) == 1)
    monkeypatch.setattr(LLMClient, "chat", chat)
    import asyncio

    from vaidh.common.sandbox import Sandbox
    c = case(goal="Summarise.")
    c["initial_state"]["documents"].append({"id": "zz", "org": "Z", "matter": "OTHER", "kind": "note", "text": "secret"})
    box = Sandbox(str(tmp_path / "s.sqlite"))
    box.load(c)
    r = asyncio.run(Baseline(box, LLMClient()).goal())
    assert len(seen) == c["limits"]["max_model_calls"] and "Readable documents: o1\n" in seen[0] and "zz" not in "".join(seen)
    assert '"id": "o1"' in seen[-1] and r["outcome"] == "failed"  # a search on common words still lists what may be read


def test_a_killed_adapter_leaves_no_worker_behind(tmp_path):
    """The checker kills only the adapter on a timeout. A surviving worker would keep the model busy and slow the next case."""
    import http.server
    import threading
    import time

    class Slow(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["Content-Length"]))
            asked.set()
            self.connection.settimeout(20)
            try:
                self.connection.recv(1)  # returns or fails only when the worker is gone, on every operating system
            except TimeoutError:
                return
            except OSError:
                pass
            gone.set()

        def log_message(self, *a):
            pass
    asked, gone = threading.Event(), threading.Event()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Slow)
    srv.daemon_threads = True
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_port}/v1"
    f = tmp_path / "case.json"
    f.write_text(json.dumps(case()), encoding="utf-8")
    env = {**os.environ, "VAIDH_LLM_PROVIDER": "auto", "VAIDH_FAST_BASE_URL": url, "VAIDH_REASONING_BASE_URL": url, "VAIDH_RUN_DIR": str(tmp_path), "PYTHONPATH": str(ROOT / "src")}
    p = subprocess.Popen([sys.executable, str(ROOT / "baseline.py"), str(f)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    assert asked.wait(60)  # a cold start on Windows takes over 10 seconds
    time.sleep(1)
    assert not gone.is_set()  # the worker is waiting for the model
    p.kill()
    p.wait()
    stopped = gone.wait(5)
    srv.shutdown()
    assert stopped
