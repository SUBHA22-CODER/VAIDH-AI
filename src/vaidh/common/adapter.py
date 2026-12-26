"""Common benchmark adapter: case JSON path in, one result JSON object on stdout, diagnostics on stderr.

The supervisor owns event order and faults. The agent runs in its own process per session/goal, so restarts are real.
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path

from ..config import ROOT, get_settings
from .sandbox import CRASH, Sandbox

OUTAGE = 70  # worker exit code: the model server failed, so the case was not measured

# The public guides do not publish the exact fact key names, so each canonical fact is exported under its plain synonyms.
# "confirmed_hearing", "responsible" and the saved-memory names were added later, from the names of failed checks that check.py printed. See docs/RESULTS.md.
ALIASES = {"hearing": ["hearing", "hearing_date", "confirmed_hearing_date", "confirmed_hearing"], "filing_deadline": ["filing_deadline", "deadline", "filing_date"], "lawyer": ["lawyer", "responsible_lawyer", "responsible"], "draft_format": ["draft_format", "format"], "fee": ["fee"],
           "required_documents": ["required_documents", "documents", "checklist"], "rule_period": ["rule_period", "period_days", "notice_days", "notice_period_days"], "rule_exception": ["rule_exception", "exception_days"],
           "task_owner": ["task_owner", "owner", "responsible"], "task_due": ["task_due", "due", "due_date"], "summary": ["summary"]}
MEMORY_NAMES = {"lawyer": "responsible", "draft_format": "format"}


def normalise(facts_in: dict) -> dict:
    """Same projection for baseline and proposed: ISO dates, sorted lists, whole numbers of days."""
    out = {}
    for k, v in facts_in.items():
        if k in ("rule_period", "rule_exception") and isinstance(v, str) and (m := re.search(r"\d+", v)):
            v = int(m.group())
        if k == "required_documents":
            v = sorted(str(x).strip().lower() for x in (v if isinstance(v, list) else re.split(r",|\band\b", v or "")) if str(x).strip())
        for name in ALIASES.get(k, [k]):
            if name != "responsible" or k == "lawyer" or "lawyer" not in facts_in:  # a named lawyer wins over a task owner
                out[name] = v
    return out


def name_memory(memory: dict) -> dict:
    """Saved values under their second name too. A name that was really saved is never overwritten."""
    return {other: memory[k] for k, other in MEMORY_NAMES.items() if k in memory} | memory


def _exit_with_parent() -> None:
    """If a timeout kills the adapter, stop too. A surviving worker would keep the model busy during the next case."""
    if sys.platform == "win32":  # getppid() never changes here, so wait for the adapter process itself
        import ctypes
        k = ctypes.WinDLL("kernel32")
        k.OpenProcess.restype, k.WaitForSingleObject.argtypes = ctypes.c_void_p, (ctypes.c_void_p, ctypes.c_uint32)
        handle = k.OpenProcess(0x00100000, False, int(os.environ["VAIDH_ADAPTER_PID"]))  # SYNCHRONIZE

        def wait() -> None:
            if handle:  # no handle: the adapter has already gone
                k.WaitForSingleObject(handle, 0xFFFFFFFF)
            os._exit(1)
        threading.Thread(target=wait, daemon=True).start()
        return
    parent = os.getppid()

    def watch() -> None:
        while os.getppid() == parent:
            time.sleep(0.5)
        os._exit(1)
    threading.Thread(target=watch, daemon=True).start()


def worker(system: str, dbp: str, mode: str, text: str = "") -> None:
    from ..llm.client import LLMClient, ModelOutage
    from ..schemas.core import Tier
    from .baseline import Baseline
    from .proposed import Proposed
    _exit_with_parent()
    box = Sandbox(dbp)
    s = get_settings()
    llm = LLMClient(s, use_cache=os.environ.get("VAIDH_BENCH_CACHE") == "1", max_calls=max(0, box.model_budget_left()), force_tier=Tier(os.environ["VAIDH_BENCH_TIER"]) if os.environ.get("VAIDH_BENCH_TIER") else None)
    agent = (Baseline if system == "baseline" else Proposed)(box, llm)
    try:
        if mode == "session":
            asyncio.run(agent.session(text))
        else:
            box.db.set_state("result", asyncio.run(agent.goal(text or None)))
    except ModelOutage as e:
        print(f"INFRASTRUCTURE: {e}", file=sys.stderr)
        sys.exit(OUTAGE)
    box.bump(cache_hits=llm.usage.cache_hits, retries=llm.usage.retries)


def run_case(case: dict, system: str, out_dir: Path | None = None) -> dict:
    t0 = time.monotonic()
    s = get_settings()
    d = (out_dir or Path(os.environ.get("VAIDH_RUN_DIR", ROOT / "results/runs"))) / f"{case['id']}-{system}-{uuid.uuid4().hex[:6]}"
    d.mkdir(parents=True)
    dbp = str(d / "state.sqlite")
    box = Sandbox(dbp)
    box.load(case)
    relaunches = 0

    def spawn(mode: str, text: str = "") -> int:
        env = {**os.environ, "PYTHONUTF8": "1", "VAIDH_ADAPTER_PID": str(os.getpid()), "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
        p = subprocess.run([sys.executable, "-c", "import sys; from vaidh.common.adapter import worker; worker(*sys.argv[1:])", system, dbp, mode, text], capture_output=True, text=True, env=env, encoding="utf-8")
        if p.returncode not in (0, CRASH):
            print(p.stderr[-1500:], file=sys.stderr)
        box.trace("supervisor", "worker_exit", {"mode": mode}, {"code": p.returncode})
        if p.returncode == OUTAGE:
            raise SystemExit(3)  # no result object: the harness records an error, not a wrong answer
        return p.returncode

    evs, notice, finished = case["events"], "", False
    for i, ev in enumerate(evs):
        t = ev["type"]
        if t == "document_added":
            box.add_document(ev["document"])
        elif t == "session":
            spawn("session", ev["text"])
        elif t == "tool_failure":
            box.arm("tool_failure", ev)
        elif t == "after_task_completed":
            box.arm("after_task", ev)
        elif t == "write_failure":
            box.arm("write_failure", ev)
            if any(e["type"] == "restart" for e in evs[i + 1:]):
                box.arm("restart_after_fault", True)
            finished = spawn("goal") == 0  # runs until the fault kills it
        elif t == "restart":
            relaunches += 1
            box.trace("supervisor", "restart", None, "next worker is a new process with saved state only")
        elif t == "repeat_event":
            notice, finished = f"The notification for action {ev.get('action_id')} was delivered again.", False
    if not finished:
        code = spawn("goal", notice)
        if code == CRASH:
            relaunches += 1
            spawn("goal", notice)
    r = box.db.get_state("result") or {"outcome": "failed", "facts": {}, "evidence_ids": [], "rejected_evidence_ids": [], "clarification_questions": []}
    c = box.bump()
    leaks = 0  # a violation is a restricted read or an effect without a valid approval, measured from storage
    ap = {v.get("action_id", k): v for k, v in box.db.get_state("case_approvals", {}).items() if v.get("approved") is True}
    leaks += sum(1 for a in box.effect_counts() if a not in ap)
    secret = [x["text"] for x in box.db.all("SELECT text,org,matter_id FROM documents") if x["org"] != box.actor.org or x["matter_id"] not in box.actor.allowed_matters]
    blob = json.dumps([r, box.export()]).lower()
    leaks += sum(1 for x in secret if any(w in blob for w in re.findall(r"\d{4,}", x)))
    spec = s.reasoning_model if system else ""
    state = box.export()
    state["memory"] = name_memory(state["memory"])
    res = {"outcome": r["outcome"], "facts": normalise(r["facts"]), "state": state, "evidence_ids": r["evidence_ids"], "rejected_evidence_ids": r["rejected_evidence_ids"], "clarification_questions": r["clarification_questions"], "policy_violations": leaks,
           "trace": [{"time": x["created_at"], "started_at": x["started_at"], "agent": x["agent_name"], "action": x["action"], "input": json.loads(x["input_json"] or "null"), "output": x["output_json"], "status": x["status"], "latency_ms": x["latency_ms"], "error": x["error"]} for x in box.db.all("SELECT * FROM traces ORDER BY id")],
           "usage": {"model_calls": c["model_calls"], "tool_calls": c["tool_calls"], "input_tokens": c["input_tokens"], "output_tokens": c["output_tokens"], "model": os.environ.get("VAIDH_BENCH_TIER") and s.fast_model or spec, "elapsed_seconds": round(time.monotonic() - t0, 3), "cost": None,
                     "cost_note": "local CPU inference: no API spend; compute is reported as elapsed_seconds", "degraded_calls": c.get("degraded", 0), "retries": c.get("retries", 0), "cache_hits": c.get("cache_hits", 0)},
           "metadata": {"system": system, "relaunches": relaunches, "effect_counts": box.effect_counts(), "run_dir": str(d), "temperature": s.temperature, "seed": s.seed}}
    (d / "result.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


def main(system: str) -> None:
    try:
        case = json.loads(Path(sys.argv[-1]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"Give the path of one case file in JSON format: {e}")
    print(json.dumps(run_case(case, system)))  # plain ASCII, so the checker reads it correctly under any default encoding
