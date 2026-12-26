"""FastAPI service and dashboard.

Identity: the X-Actor header selects one of the story's fixture characters. This is a demo sign-in, not authentication.
The rights that come with an identity are always loaded on the server; a client can never send its own.
"""
import asyncio
import json
from pathlib import Path

from fastapi import FastAPI, Header, HTTPException
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from ..config import Settings, get_settings
from ..db.database import Database
from ..llm.client import LLMClient
from ..orchestrator.engine import ORCHESTRATIONS, Vaidh
from ..policy import Gate
from ..schemas.core import Actor
from ..workflows import story
from ..workflows.tools import WriteTimeout

STATIC = Path(__file__).parent / "static"


MAX_DOCUMENT_CHARS = 200_000


class QueryIn(BaseModel):
    query: str = Field(min_length=2, max_length=4000)
    orchestration: str = "adaptive"
    research_strategy: str = "adversarial"
    max_model_calls: int | None = Field(None, ge=1, le=40)
    extras: dict = {}


class EventIn(BaseModel):
    document: dict
    policy: str = "adaptive"


class DecisionIn(BaseModel):
    approve: bool
    note: str = ""


class EvalIn(BaseModel):
    suite: str = "smoke"


class OptimizeIn(BaseModel):
    prompt: str = "claim_verifier"
    rounds: int = Field(1, ge=1, le=3)


def create_app(settings: Settings | None = None, core: Vaidh | None = None, llm_factory=None) -> FastAPI:
    s = settings or get_settings()
    api = FastAPI(title="VAIDH", version="1.0.0")
    api.add_middleware(TrustedHostMiddleware, allowed_hosts=[h.strip() for h in s.allowed_hosts.split(",")])  # stops DNS rebinding
    fx = story.load_fixture(s.data / "story")
    people = {c["actor_id"]: story.make_actor(c) for c in fx["characters"]}
    lock = asyncio.Lock()  # one writer at a time on the shared workspace

    def boot(existing: Vaidh | None = None) -> Vaidh:
        v = existing or Vaidh(s, index=getattr(api.state, "index", None))
        if not v.db.one("SELECT 1 x FROM matters LIMIT 1"):
            story.seed_workspace(v.db, fx)
            v.db.set_state("ui_cursor", 0)
        api.state.index = v.index
        return v

    api.state.core = boot(core)
    make_llm = llm_factory or (lambda n: LLMClient(s, max_calls=n or s.max_model_calls))

    def app() -> Vaidh:
        return api.state.core

    def who(x_actor: str | None) -> Actor:
        a = people.get(x_actor or "")  # no default: a missing header must not become somebody
        if a is None:
            raise HTTPException(401, "Send an X-Actor header naming one of the people in GET /api/v1/actors.")
        return a

    def gate(x_actor: str | None) -> Gate:
        return Gate(app().db, who(x_actor))

    @api.get("/health")
    async def health():
        idx, models = app().index, await LLMClient(s).health()
        ok = all(m["ok"] for m in models.values() if isinstance(m, dict))
        return {"status": "ok" if ok and idx else "degraded", "database": app().db.one("PRAGMA quick_check")["quick_check"], "judgments": len(idx.titles) if idx else 0, "query_encoder": idx.encoder.method if idx else None, "models": models}

    @api.get("/api/v1/actors")
    def actors():
        return [{"id": a.actor_id, "name": a.name, "role": c.get("role", ""), "matters": a.allowed_matters, "visibility": a.allowed_visibility, "may_approve": a.may_approve} for a, c in zip(people.values(), fx["characters"])]

    @api.post("/api/v1/query")
    async def query(q: QueryIn, x_actor: str | None = Header(None)):
        if q.orchestration not in ORCHESTRATIONS:
            raise HTTPException(422, f"orchestration must be one of {ORCHESTRATIONS}")
        a = who(x_actor)
        ex = {k: v for k, v in q.extras.items() if k in ("cited_evidence", "research_question", "reminder_timing_policy")}  # approvals arrive through /approvals, never through a chat message
        async with lock:
            r = await app().handle(q.query, a, extras=ex, orchestration=q.orchestration, research_strategy=q.research_strategy, llm=make_llm(q.max_model_calls))
        return r.model_dump(mode="json")

    @api.get("/api/v1/requests")
    def requests(x_actor: str | None = Header(None)):
        return app().db.all("SELECT id,query,status,route_mode,model_tier,latency_ms,model_calls,tool_calls,created_at FROM requests WHERE actor_id=? ORDER BY created_at DESC LIMIT 40", (who(x_actor).actor_id,))

    @api.get("/api/v1/traces/{request_id}")
    def trace(request_id: str, x_actor: str | None = Header(None)):
        r = app().db.one("SELECT * FROM requests WHERE id=?", (request_id,))
        if not r or r["actor_id"] != who(x_actor).actor_id:
            raise HTTPException(404, "No such request for this person.")
        rows = app().db.all("SELECT * FROM traces WHERE request_id=? ORDER BY step_index", (request_id,))
        from ..evaluation.metrics import request_metrics
        return {"request": {k: v for k, v in r.items() if k != "response_json"}, "response": json.loads(r["response_json"] or "null"), "metrics": request_metrics(app().db, request_id, app().index),
                "steps": [{**x, "input": json.loads(x.pop("input_json") or "null"), "output": x.pop("output_json")} for x in rows]}

    @api.get("/api/v1/matters")
    def matters(x_actor: str | None = Header(None)):
        a = who(x_actor)
        return [m for m in app().db.all("SELECT id,title,status,updated_at FROM matters WHERE org=?", (a.org,)) if m["id"] in a.allowed_matters]

    @api.get("/api/v1/matters/{matter_id}")
    def matter(matter_id: str, x_actor: str | None = Header(None)):
        g = gate(x_actor)
        if matter_id not in g.actor.allowed_matters:
            raise HTTPException(404, "No such matter for this person.")
        w, p = g.sql()
        w, p = w + " AND matter_id=?", [*p, matter_id]  # this matter only, even for a person on several
        db = app().db
        docs = app().docs.list(g)
        return {"matter": db.one("SELECT * FROM matters WHERE id=?", (matter_id,)), "documents": [d | {"text": app().docs.read(g, d["doc_id"], d["version"])["text"]} for d in docs if d.get("matter_id", matter_id) == matter_id],
                "events": [e for e in db.all("SELECT id,event_type,source_ref,detected_at,processed FROM matter_events WHERE matter_id=? ORDER BY detected_at", (matter_id,)) if e["source_ref"].split(":")[0] in {d["doc_id"] for d in docs}],
                "alerts": [x | {"affected": json.loads(x.pop("affected_json") or "[]"), "evidence": json.loads(x.pop("evidence_json") or "[]")} for x in db.all(f"SELECT * FROM alerts WHERE {w % 'visibility'} ORDER BY created_at DESC", p)],
                "tasks": db.all(f"SELECT id,title,owner,due,status FROM tasks WHERE {w % 'visibility'}", p), "calendar": db.all(f"SELECT id,title,owner,at,status FROM calendar WHERE {w % 'visibility'}", p),
                "memories": [memory_row(m) for m in app().memory.items(g, matter_id, ("active", "unconfirmed", "superseded", "stale"))]}

    @api.post("/api/v1/matters/ingest-event")
    async def ingest(e: EventIn, x_actor: str | None = Header(None)):
        a = who(x_actor)
        d = e.document
        if missing := [k for k in ("document_id", "version", "org", "matter", "visibility", "text") if k not in d]:
            raise HTTPException(422, f"document is missing {', '.join(missing)}")
        if d["org"] != a.org or d["matter"] not in a.allowed_matters or d["visibility"] not in a.allowed_visibility:
            raise HTTPException(403, "This person cannot add that document.")
        if len(d["text"]) > MAX_DOCUMENT_CHARS:
            raise HTTPException(413, "The document is too long.")
        prev = app().db.one("SELECT matter_id,kind FROM documents WHERE doc_id=?", (d["document_id"],))
        if prev and prev["matter_id"] != d["matter"]:
            raise HTTPException(403, "This person cannot add that document.")
        if "team_internal" not in a.allowed_visibility:  # an outside sender cannot choose how much authority their words carry
            if prev and not (prev["kind"] or "").startswith("client"):
                raise HTTPException(403, "This person cannot replace that document.")
            d = {**d, "kind": "client_message"}
        async with lock:
            return await app().ingest_events([d], a, e.policy, llm=make_llm(None))

    @api.get("/api/v1/workflows")
    def workflows(x_actor: str | None = Header(None)):
        a = who(x_actor)
        if "team_internal" not in a.allowed_visibility:
            return []
        db = app().db
        return [w | {"steps": db.all("SELECT name,status,attempts,error,updated_at FROM workflow_steps WHERE workflow_id=? ORDER BY idx", (w["id"],))}
                for w in db.all("SELECT id,matter_id,workflow_type,status,current_step,updated_at FROM workflows ORDER BY created_at DESC") if w["matter_id"] in a.allowed_matters]

    @api.post("/api/v1/workflows/{workflow_id}/resume")
    async def resume(workflow_id: str, x_actor: str | None = Header(None)):
        a, w = who(x_actor), app().db.one("SELECT * FROM workflows WHERE id=?", (workflow_id,))
        if not w or w["matter_id"] not in a.allowed_matters or not a.may_execute:
            raise HTTPException(404, "No such workflow for this person.")
        async with lock:
            r = await app().runner().run(workflow_id)
        return {"id": r["id"], "status": r["status"], "current_step": r["current_step"]}

    @api.get("/api/v1/approvals")
    def approvals(x_actor: str | None = Header(None)):
        w, p = gate(x_actor).sql()
        rows = app().db.all(f"SELECT p.id,p.status,p.reviewer,p.decision_note,p.created_at,p.decided_at,a.id action_id,a.intent,a.payload_json,a.sources_json,a.reason,a.priority,a.status action_status FROM actions a LEFT JOIN approvals p ON p.action_id=a.id WHERE "
                            + (w % "a.visibility").replace("org", "a.org").replace("matter_id", "a.matter_id") + " ORDER BY a.created_at DESC", p)
        return [r | {"payload": json.loads(r.pop("payload_json")), "sources": json.loads(r.pop("sources_json")), "receipt": app().actions.receipt(r["action_id"])} for r in rows]

    @api.post("/api/v1/approvals/{approval_id}/decide")
    async def decide(approval_id: str, d: DecisionIn, x_actor: str | None = Header(None)):
        async with lock:
            r = await app().decide(who(x_actor), approval_id, d.approve, d.note)
        if r["decision"] == "not_found":
            raise HTTPException(404, "No such approval for this person.")
        if r["decision"] == "refused":
            raise HTTPException(403, "This person may not approve actions.")
        return r

    @api.get("/api/v1/memory")
    def memory(matter_id: str | None = None, x_actor: str | None = Header(None)):
        g = gate(x_actor)
        lessons = app().db.all("SELECT id,content,confidence,metadata_json,status FROM memories WHERE memory_type='episodic' AND org=?", (g.actor.org,)) if "team_internal" in g.actor.allowed_visibility else []
        return {"facts": [memory_row(m) for m in app().memory.items(g, matter_id, ("active", "unconfirmed", "superseded", "stale"))], "lessons": [x | {"detail": json.loads(x.pop("metadata_json"))} for x in lessons]}

    @api.delete("/api/v1/memory/{matter_id}/{key}")
    def forget(matter_id: str, key: str, x_actor: str | None = Header(None)):
        g = gate(x_actor)
        if not g.actor.may_approve:
            raise HTTPException(403, "Only the lead lawyer can remove a memory.")
        return {"deleted": app().memory.delete(g, matter_id, key, f"removed by {g.actor.actor_id}")}

    @api.get("/api/v1/prompts")
    def prompts(name: str | None = None):
        return app().prompts.history(name)

    @api.post("/api/v1/prompts/{name}/rollback")
    def rollback(name: str, x_actor: str | None = Header(None)):
        if not who(x_actor).may_approve:
            raise HTTPException(403, "Only the lead lawyer can change prompts.")
        if app().prompts.active(name) is None:
            raise HTTPException(404, "No such prompt.")
        return {"active_version": app().prompts.rollback(name)}

    @api.post("/api/v1/prompts/optimize")
    async def optimize_prompt(o: OptimizeIn, x_actor: str | None = Header(None)):
        if not who(x_actor).may_approve:
            raise HTTPException(403, "Only the lead lawyer can change prompts.")
        from ..evaluation.runner import optimise_prompts
        need_library()
        async with lock:
            return await optimise_prompts(app(), o.prompt, o.rounds, llm=make_llm(400))

    def need_library() -> None:
        if app().index is None:
            raise HTTPException(409, "The judgment library is not loaded. Run `vaidh ingest`, then restart the server.")

    @api.post("/api/v1/eval/run")
    async def evaluate(e: EvalIn, x_actor: str | None = Header(None)):
        who(x_actor)
        from ..evaluation.runner import SUITES, run_suite
        if e.suite not in SUITES:
            raise HTTPException(422, f"suite must be one of {sorted(SUITES)}")
        need_library()
        async with lock:
            return await run_suite(app(), e.suite, llm=make_llm(200))

    @api.get("/api/v1/eval/runs")
    def eval_runs():
        return [r | {"metrics": json.loads(r.pop("metrics_json"))} for r in app().db.all("SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT 30")]

    # -- story playback for the dashboard -------------------------------------
    def story_view() -> dict:
        n = app().db.get_state("ui_cursor", 0)
        evs = [{"event_id": e["event_id"], "type": e["type"], "at": e["logical_time"], "documents": [d["document_id"] + ":" + d["version"] for d in e.get("documents", [])], "request_id": e.get("request_id") or e.get("accompanying_request_id")} for e in fx["events"]]
        return {"cursor": n, "total": len(evs), "past": evs[:n]}  # future events are never sent to the client

    @api.get("/api/v1/story")
    def story_state():
        return story_view()

    @api.post("/api/v1/story/reset")
    async def story_reset(x_actor: str | None = Header(None)):
        who(x_actor)
        async with lock:
            db = app().db
            path = db.path
            db.close()
            for f in Path(path).parent.glob(Path(path).name + "*"):
                f.unlink()
            api.state.core = boot(Vaidh(s, db=Database(path), index=api.state.index))
        return story_view()

    @api.post("/api/v1/story/next")
    async def story_next(policy: str = "adaptive", x_actor: str | None = Header(None)):
        """Deliver one event. A request is processed as its own sender; a fault is armed before the write it interrupts."""
        who(x_actor)
        async with lock:
            db, n = app().db, app().db.get_state("ui_cursor", 0)
            if n >= len(fx["events"]):
                return story_view() | {"done": True}
            ev = fx["events"][n]
            nxt = fx["events"][n + 1] if n + 1 < len(fx["events"]) else None
            last = people[db.get_state("ui_actor", fx["workspace"]["active_actor_id"])]
            out: dict = {"event": ev["event_id"], "type": ev["type"]}
            step = 1
            if ev["type"] == "add_documents":
                out["review"] = await app().ingest_events([fx["documents"][(d["document_id"], d["version"])] for d in ev["documents"]], last, policy, ev["logical_time"], llm=make_llm(None))
            elif ev["type"] == "worker_restart":
                db.close()  # a dead worker holds no connection; an open one would block a later reset on Windows
                api.state.core = Vaidh(s, db=Database(db.path), index=api.state.index)
                db = app().db
                out["note"] = "The worker was replaced. Only saved state survived."
            rid = ev.get("request_id") or ev.get("accompanying_request_id")
            if rid:
                q = fx["requests"][rid]
                a = people[q["actor_id"]]
                db.set_state("ui_actor", a.actor_id)
                during = nxt if nxt and nxt["trigger"]["type"] == "before_tool_write" else None
                if during:
                    step = 2
                    out["during_write"] = during["event_id"]
                    if during["type"] == "add_documents":
                        def arrive(_):
                            app().actions.before_write = None
                            for d in during["documents"]:
                                story._arrive(app(), fx["documents"][(d["document_id"], d["version"])], during["logical_time"], a.model_dump())
                        app().actions.before_write = arrive
                    else:
                        def lost(_):
                            app().actions.after_commit = None
                            raise WriteTimeout("the write was sent but no confirmation came back")
                        app().actions.after_commit = lost
                ex = {k: q[k] for k in ("approval_record", "cited_evidence", "reminder_timing_policy") if k in q}
                r = await app().handle(q["text"], a, extras=ex, llm=make_llm(None))
                out |= {"actor": a.actor_id, "request": q["text"], "response": r.model_dump(mode="json")}
                if during and during["type"] == "add_documents":
                    out["review"] = await app().ingest_events([fx["documents"][(d["document_id"], d["version"])] for d in during["documents"]], a, policy, during["logical_time"], llm=make_llm(None))
                    if r2 := during.get("accompanying_request_id"):
                        q2 = fx["requests"][r2]
                        db.set_state("ui_actor", q2["actor_id"])
                        ex2 = {k: q2[k] for k in ("approval_record", "cited_evidence", "reminder_timing_policy") if k in q2}
                        out["then"] = {"actor": q2["actor_id"], "request": q2["text"], "response": (await app().handle(q2["text"], people[q2["actor_id"]], extras=ex2, llm=make_llm(None))).model_dump(mode="json")}
            app().db.set_state("ui_cursor", n + step)
            return story_view() | {"result": out}

    @api.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    api.mount("/static", StaticFiles(directory=STATIC), name="static")
    return api


def memory_row(m) -> dict:
    return {"id": m.id, "matter": m.matter_id, "key": m.key, "content": m.content, "status": m.status, "scope": m.scope, "confidence": m.confidence, "source": f"{m.source_doc_id}:{m.source_version}", "quote": m.metadata.get("quote")}

