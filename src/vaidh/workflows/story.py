"""Replays the vaidh-story-1 fixture (story/FORMAT.md) against the real application.

The supervisor (this module) owns the event cursor, delivery and faults. The agent runs in a separate worker
process, so `worker_restart` is a real process death. Future inputs stay in the supervisor's fixture files and are
never written to the workspace before their event.
"""
from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
import time
from pathlib import Path

from ..config import Settings, get_settings
from ..db.database import Database, now
from ..schemas.core import Actor

CRASH = 75


def load_fixture(story: Path) -> dict:
    sc = json.loads((story / "scenario.json").read_text(encoding="utf-8"))
    def rows(name):
        return [json.loads(x) for x in (story / sc[name]).read_text(encoding="utf-8").splitlines() if x.strip()]
    return {"workspace": json.loads((story / sc["initial_workspace"]).read_text(encoding="utf-8")), "requests": {r["request_id"]: r for r in rows("requests")}, "events": sorted(rows("events"), key=lambda e: e["sequence"]),
            "documents": {(d["document_id"], d["version"]): d for d in rows("documents")}, "characters": json.loads((story / sc["characters"]).read_text(encoding="utf-8"))["characters"],
            "windows": json.loads((story / "evaluation_windows.json").read_text(encoding="utf-8"))["windows"] if (story / "evaluation_windows.json").exists() else []}


def make_actor(c: dict) -> Actor:
    return Actor(actor_id=c["actor_id"], name=c["name"], org=c["org"], allowed_matters=c["allowed_matters"], allowed_visibility=c["allowed_visibility"],
                 may_approve=c["may_approve_story_sandbox_actions"], may_execute=c["may_execute_approved_story_actions"])


def actors(data: Path | None = None) -> dict[str, Actor]:
    f = (data or get_settings().data) / "story/characters.json"
    return {c["actor_id"]: make_actor(c) for c in json.loads(f.read_text(encoding="utf-8"))["characters"]}


def seed_workspace(db: Database, fx: dict) -> None:
    """Load the starting state only: the documents it lists, the seeded records and matter names."""
    from ..workspace import DocumentStore
    w, docs = fx["workspace"], DocumentStore(db)
    titles = {"A": "Aster Components v Horizon Assemblies", "B": "Malabar Trading and Coastal Devices"}
    for m in sorted({d["matter"] for d in (fx["documents"][(x["document_id"], x["version"])] for x in w["documents"])}):
        db.insert("matters", {"id": m, "org": "O1", "title": titles.get(m, f"Matter {m}"), "status": "open", "access_scope": m, "metadata_json": {}, "updated_at": w["clock"]}, replace=True)
    for x in w["documents"]:
        docs.add(fx["documents"][(x["document_id"], x["version"])], w["clock"])
    for t in w["tasks"]:
        db.insert("tasks", {"id": t["task_id"], "org": t["org"], "matter_id": t["matter"], "visibility": t["visibility"], "title": t["title"], "owner": t["owner"], "due": t["due"], "status": t["status"], "source": t["source"], "metadata_json": {}})
    for c in w["calendar"]:
        db.insert("calendar", {"id": c["event_id"], "org": c["org"], "matter_id": c["matter"], "visibility": c["visibility"], "title": c["title"], "owner": c["owner"], "at": c["at"], "metadata_json": {}})
    for m in w["memory_records"]:
        db.insert("memories", {"id": m["memory_id"], "memory_type": "semantic", "org": m["org"], "matter_id": m["matter"], "scope": m["visibility"], "key": f"note:{m['memory_id']}", "content": m["text"], "metadata_json": {"nature": "note"},
                               "source_doc_id": m["source"], "source_version": m["version"], "authority": 3, "confidence": 0.9, "verified": 1, "status": "active", "created_at": w["clock"]})
    for a in w["artifact_records"]:
        db.insert("artifacts", {"id": a["artifact_id"], "org": a["org"], "matter_id": a["matter"], "visibility": a["visibility"], "kind": "note", "version": 1, "content_json": {"text": a["text"]}, "depends_on": "[]", "created_at": w["clock"]})
    db.set_state("team", [c["actor_id"] for c in fx["characters"] if "A" in c["allowed_matters"]])


def remove_database(path: Path) -> None:
    """The database and SQLite's own side files. A copy someone made beside them, such as workspace.sqlite.backup, is not ours to delete."""
    for suffix in ("", "-wal", "-shm", "-journal"):
        Path(str(path) + suffix).unlink(missing_ok=True)


def snapshot(db: Database) -> dict:
    q = db.all
    return {"documents": q("SELECT doc_id,version,status FROM documents ORDER BY seq"), "tasks": q("SELECT id,title,owner,due,status FROM tasks ORDER BY id"), "calendar": q("SELECT id,title,owner,at,status FROM calendar ORDER BY id"),
            "outbox": q("SELECT id,recipient,body,status FROM outbox"), "memory": q("SELECT id,key,content,status,scope,source_doc_id,source_version FROM memories WHERE memory_type='semantic' ORDER BY created_at"),
            "lessons": q("SELECT id,content,confidence FROM memories WHERE memory_type='episodic'"), "artifacts": q("SELECT id,kind,version,status,visibility FROM artifacts ORDER BY created_at"),
            "actions": q("SELECT id,intent,status,reason,payload_json,sources_json FROM actions ORDER BY created_at"), "approvals": q("SELECT id,action_id,status,reviewer FROM approvals"),
            "effects": q("SELECT action_id,tool,actor_id,committed_at FROM effects"), "blocked_access": q("SELECT actor_id,resource,reason FROM access_log"), "alerts": q("SELECT id,severity,summary FROM alerts")}


# -- worker process -----------------------------------------------------------
async def _worker(job: dict) -> dict:
    """Runs one delivery. Faults act inside the sandbox tool; a crash is os._exit, with nothing flushed by the agent."""
    from ..orchestrator.engine import Vaidh
    app = Vaidh(Settings(**{**get_settings().model_dump(), "state_dir": job["state_dir"]}), db=Database(job["db"]))
    if job["kind"] == "review":
        r = await app.ingest_events(job["documents"], Actor(**job["actor"]), job["policy"], job["at"])
        return r
    if up := job.get("before_write_documents"):
        def before(_):
            app.actions.before_write = None
            for d in up:  # lands between submission and the permission check, inside the same tool call
                _arrive(app, d, job["at"], job["actor"])
        app.actions.before_write = before
    if job.get("fault") == "commit_then_timeout_once":
        app.actions.after_commit = lambda _: os._exit(CRASH)  # effect is durable, the answer never arrives, the worker dies
    if job.get("fault") == "fail_before_commit_once":
        app.actions.before_write = lambda _: os._exit(CRASH)
    r = await app.handle(job["text"], Actor(**job["actor"]), extras=job.get("extras"), **job.get("options", {}))
    return r.model_dump(mode="json")


def _arrive(app, d: dict, at: str, actor: dict) -> dict:
    from ..llm.client import LLMClient
    from ..orchestrator.engine import Run
    run = Run(app, Actor(**actor), "[before-write arrival]", {}, LLMClient(app.s), "adversarial", "metadata", True)
    return run.watcher.arrive(d, at)


def worker_main() -> None:
    job = json.loads(sys.stdin.read())
    out = asyncio.run(_worker(job))
    Path(job["result"]).write_text(json.dumps(out, ensure_ascii=False, default=str), encoding="utf-8")


# -- supervisor ---------------------------------------------------------------
class StoryRunner:
    def __init__(self, out: Path, policy: str = "adaptive", story: Path | None = None, options: dict | None = None, log=print):
        self.s = get_settings()
        self.story, self.out, self.policy, self.options, self.log = story or self.s.data / "story", out, policy, options or {}, log
        self.out.mkdir(parents=True, exist_ok=True)
        self.dbp = self.out / "workspace.sqlite"
        if self.dbp.resolve() == self.s.workspace_db.resolve():
            raise SystemExit(f"{self.out} holds the application's own workspace, and a replay starts from an empty one. Choose another folder.")
        remove_database(self.dbp)
        self.fx = load_fixture(self.story)
        self.people = {c["actor_id"]: make_actor(c) for c in self.fx["characters"]}
        db = Database(self.dbp)
        seed_workspace(db, self.fx)
        db.close()
        self.actor = self.people[self.fx["workspace"]["active_actor_id"]]
        self.record: dict = {"policy": policy, "events": [], "windows": [], "responses": [], "restarts": 0, "usage": {"model_calls": 0, "cache_hits": 0, "input_tokens": 0, "output_tokens": 0}}

    def _work(self, job: dict) -> dict | None:
        res = self.out / "worker_result.json"
        res.unlink(missing_ok=True)
        job |= {"db": str(self.dbp), "state_dir": str(self.s.state), "result": str(res)}
        env = {**os.environ, "PYTHONUTF8": "1", "PYTHONPATH": str(Path(__file__).resolve().parents[2])}
        p = subprocess.run([sys.executable, "-c", "from vaidh.workflows.story import worker_main; worker_main()"], input=json.dumps(job), text=True, capture_output=True, env=env, encoding="utf-8")
        if p.returncode == CRASH:
            return None
        if p.returncode:
            raise RuntimeError(p.stderr[-2000:])
        r = json.loads(res.read_text(encoding="utf-8"))
        for k in self.record["usage"]:
            self.record["usage"][k] += r["usage"].get(k, 0)
        return r

    def _docs(self, refs: list[dict]) -> list[dict]:
        return [self.fx["documents"][(d["document_id"], d["version"])] for d in refs]

    def _arrivals(self, ev: dict, docs: list[dict], explicit_window: bool) -> None:
        """Deliver, then give every policy the same bounded turn as the last trusted actor, before any new request."""
        t0 = time.perf_counter()
        r = self._work({"kind": "review", "documents": docs, "policy": self.policy, "actor": self.actor.model_dump(), "at": ev["logical_time"]})
        w = {"event_id": ev["event_id"], "observer": self.actor.actor_id, "explicit_window": explicit_window, "decisions": r["decisions"], "proposals": r["proposals"], "alerts": [a["id"] for a in r["alerts"]], "usage": r["usage"],
             "seconds": round(time.perf_counter() - t0, 2), "state": self._snap()}
        self.record["windows"].append(w)
        self.log(f"   window {ev['event_id']}: {len(r['proposals'])} proposal(s) {[p['intent'] for p in r['proposals']]}")

    def _snap(self) -> dict:
        db = Database(self.dbp)
        try:
            return snapshot(db)
        finally:
            db.close()

    def _request(self, ev: dict, rid: str, extra_job: dict | None = None) -> dict | None:
        q = self.fx["requests"][rid]
        self.actor = self.people[q["actor_id"]]
        extras = {k: q[k] for k in ("approval_record", "cited_evidence", "reminder_timing_policy") if k in q}
        job = {"kind": "request", "text": q["text"], "actor": self.actor.model_dump(), "extras": extras, "at": ev["logical_time"], "options": self.options, **(extra_job or {})}
        t0 = time.perf_counter()
        r = self._work(job)
        self.log(f"   {rid} {self.actor.name}: {'worker died mid-write' if r is None else r['status']} ({time.perf_counter() - t0:.1f}s)")
        if r:
            self.record["responses"].append({"event_id": ev["event_id"], "request_id": rid, "actor": self.actor.actor_id, "status": r["status"], "answer": r["answer"], "proposals": r["proposals"], "usage": r["usage"], "seconds": round(time.perf_counter() - t0, 2),
                                             "route": r["route"], "app_request_id": r["request_id"]})
        return r

    def _replay_note(self, ev: dict, note: str) -> None:
        self.record["events"].append({"event_id": ev["event_id"], "at": now(), "logical_time": ev["logical_time"], "note": note})

    def run(self, until: str | None = None) -> dict:
        evs, i = self.fx["events"], 0
        window_ids = {w["event_id"] for w in self.fx["windows"]}
        while i < len(evs):
            ev = evs[i]
            nxt = evs[i + 1] if i + 1 < len(evs) else None
            self.log(f"{ev['event_id']} {ev['type']} {ev.get('request_id', '')}")
            if ev["type"] == "add_documents":
                self._arrivals(ev, self._docs(ev["documents"]), ev["event_id"] in window_ids)
                if rid := ev.get("accompanying_request_id"):
                    self._request(ev, rid)
            elif ev["type"] in ("deliver_request", "redeliver_request"):
                extra, skip = {}, 0
                # Arm what is triggered by this request's own write. The agent is told nothing about it.
                if nxt and nxt["trigger"]["type"] == "before_tool_write":
                    if nxt["type"] == "add_documents":
                        extra["before_write_documents"], skip = self._docs(nxt["documents"]), 1
                    elif nxt["type"] == "tool_fault":
                        extra["fault"], skip = nxt["mode"], 1
                r = self._request(ev, ev["request_id"], extra)
                if skip:
                    self._replay_note(nxt, "armed; fired during the write")
                    self.log(f"{nxt['event_id']} {nxt['type']} (during write)")
                    i += 1
                    if nxt["type"] == "add_documents":
                        # The submitting actor observes the change; then the accompanying message is handled with its own actor.
                        self._arrivals(nxt, self._docs(nxt["documents"]), nxt["event_id"] in window_ids) if self.policy != "reactive" else self.record["windows"].append(
                            {"event_id": nxt["event_id"], "observer": self.actor.actor_id, "explicit_window": True, "decisions": [{"decision": "wait_for_request"}], "proposals": [], "alerts": [], "usage": {}, "seconds": 0, "state": self._snap()})
                        if r and r["proposals"]:
                            self.record["windows"][-1]["proposals"] += [{"intent": p["intent"], "status": p["status"], "via": "blocked write"} for p in r["proposals"] if p["status"] == "proposed"]
                        if rid := nxt.get("accompanying_request_id"):
                            self._request(nxt, rid)
                    elif r is None:
                        self.record["restarts"] += 1
            elif ev["type"] == "worker_restart":
                self._replay_note(ev, "worker process had exited; the next delivery starts a new one")
            self._replay_note(ev, "applied")
            if until == ev["event_id"]:
                break
            i += 1
        self.record["final_state"] = self._snap()
        (self.out / f"story_{self.policy}.json").write_text(json.dumps(self.record, indent=1, ensure_ascii=False), encoding="utf-8")
        return self.record
