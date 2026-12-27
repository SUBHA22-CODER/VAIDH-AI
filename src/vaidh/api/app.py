"""FastAPI service and dashboard.

Identity: the X-Actor header selects one of the story's fixture characters. This is a demo sign-in, not authentication.
The rights that come with an identity are always loaded on the server; a client can never send its own.
"""
import asyncio
import json
import logging
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Literal

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, StringConstraints

from ..config import Settings, get_settings
from ..db.database import Database
from ..investigation.pipeline import STRATEGIES
from ..investigation import challenge
from ..llm.client import LLMClient, LLMError, ModelOutage
from ..orchestrator.engine import ORCHESTRATIONS, Vaidh
from ..policy import Gate, check
from ..schemas.core import Actor
from ..workflows import story
from ..workflows.tools import WriteTimeout

STATIC = Path(__file__).parent / "static"


MAX_DOCUMENT_CHARS = 200_000
MAX_BODY_BYTES = 2_000_000
Policy = Literal["reactive", "proactive", "adaptive"]
Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=4000)]
log = logging.getLogger(__name__)


class Guard:
    """Around every reply: a limit on what a client may send, and headers that tell the browser to trust this page's own files only."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        got, path = 0, scope["path"]

        async def limited():
            nonlocal got
            m = await receive()
            got += len(m.get("body", b""))
            if got > MAX_BODY_BYTES:
                raise HTTPException(413, "The request is too large.")
            return m

        async def marked(m):
            if m["type"] == "http.response.start":
                extra = {"x-content-type-options": "nosniff", "x-frame-options": "DENY", "referrer-policy": "no-referrer"}
                if not path.startswith(("/docs", "/redoc")):  # FastAPI's own help page loads its script from elsewhere
                    extra["content-security-policy"] = "default-src 'none'; script-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'"
                if path.startswith("/api/"):
                    extra["cache-control"] = "no-store"
                m["headers"] = [*m.get("headers", []), *((k.encode(), v.encode()) for k, v in extra.items())]
            await send(m)
        await self.app(scope, limited, marked)


class PassageIn(BaseModel):
    document_id: str = Field(min_length=1, max_length=100)
    source_version: str = Field("clean_v1", max_length=40)
    start: int = Field(ge=0)
    end: int = Field(ge=1)


class TimingIn(BaseModel):
    local_time: str = Field(pattern=r"^([01]\d|2[0-3]):[0-5]\d:[0-5]\d$")
    calendar_days_before_confirmed_hearing: int = Field(ge=0, le=60)
    owner: str = Field("nisha", pattern=r"^[a-z]{1,40}$")


class ExtrasIn(BaseModel):
    """Any other key is dropped. Approvals arrive through /approvals, never through a chat message."""
    cited_evidence: list[PassageIn] | None = Field(None, max_length=10)
    research_question: Question | None = None
    reminder_timing_policy: TimingIn | None = None


class DocumentIn(BaseModel):
    document_id: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,99}$")
    version: str = Field(pattern=r"^[A-Za-z0-9_.-]{1,20}$")
    org: str = Field(max_length=40)
    matter: str = Field(max_length=40)
    visibility: Literal["matter_shared", "team_internal", "lawyer_private"]
    kind: str | None = Field(None, max_length=40)
    text: str = Field(min_length=1)


class QueryIn(BaseModel):
    query: Question
    orchestration: str = "adaptive"
    research_strategy: str = "adversarial"
    max_model_calls: int | None = Field(None, ge=1, le=40)
    extras: ExtrasIn = ExtrasIn()


class EventIn(BaseModel):
    document: DocumentIn
    policy: Policy = "adaptive"


class DecisionIn(BaseModel):
    approve: bool
    note: str = Field("", max_length=1000)


class EvalIn(BaseModel):
    suite: str = "smoke"


class OptimizeIn(BaseModel):
    prompt: Literal["claim_verifier"] = "claim_verifier"  # the only instruction with labelled examples to test it on
    rounds: int = Field(1, ge=1, le=3)


class PassageIn(BaseModel):
    document_id: str = Field(max_length=100)
    start: int = Field(ge=0)
    end: int = Field(ge=1)


class ChallengeIn(BaseModel):
    claim: str = Field(min_length=8, max_length=600)
    evidence: list[PassageIn] = Field(min_length=1, max_length=4)


def create_app(settings: Settings | None = None, core: Vaidh | None = None, llm_factory=None) -> FastAPI:
    s = settings or get_settings()

    @asynccontextmanager
    async def lifespan(_):
        async with lock:  # finish approved work that a crash interrupted; the ledger decides what is still missing
            try:
                await app().runner().resume_all()
            except sqlite3.Error:  # start all the same: the work stays saved and can be resumed from the page
                log.exception("unfinished work was not resumed")
        yield

    api = FastAPI(title="VAIDH", version="1.0.0", lifespan=lifespan)
    api.add_middleware(Guard)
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

    @api.exception_handler(RequestValidationError)
    async def bad_request(_: Request, e: RequestValidationError):
        return JSONResponse({"detail": "; ".join(f"{'.'.join(str(x) for x in d['loc'][1:]) or 'request'}: {'the text is too long, the limit is ' + str(d['ctx']['max_length']) + ' characters' if d['type'] == 'string_too_long' else d['msg']}" for d in e.errors()[:5])}, 422)

    async def model_down(_: Request, e: Exception):
        log.warning("model server: %s", e)
        return JSONResponse({"detail": "The model server did not answer. Start it and try again, or set VAIDH_LLM_PROVIDER=mock to use the offline rules."}, 503)
    api.add_exception_handler(LLMError, model_down)
    api.add_exception_handler(ModelOutage, model_down)

    @api.exception_handler(sqlite3.Error)
    async def database_down(_: Request, e: sqlite3.Error):
        log.error("workspace database", exc_info=e)
        return JSONResponse({"detail": "The workspace database did not answer. Nothing was changed by this request. Try again."}, 503)

    @api.exception_handler(Exception)
    async def unexpected(_: Request, e: Exception):
        return JSONResponse({"detail": "Something went wrong inside VAIDH. The details are in the window where it is running."}, 500)

    def sees_all_of(viewer: Actor, other: Actor) -> bool:
        return viewer.org == other.org and set(other.allowed_matters) <= set(viewer.allowed_matters) and set(other.allowed_visibility) <= set(viewer.allowed_visibility)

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
        if q.research_strategy not in STRATEGIES:
            raise HTTPException(422, f"research_strategy must be one of {tuple(STRATEGIES)}")
        a = who(x_actor)
        ex = q.extras.model_dump(exclude_none=True)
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
        if any(x["agent_name"] == "disclosure_guard" for x in rows):  # the steps behind a blocked answer hold what was blocked
            rows = [x | {"input_json": None, "output_json": None} for x in rows]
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
        d = e.document.model_dump(exclude_none=True)
        if d["org"] != a.org or d["matter"] not in a.allowed_matters or d["visibility"] not in a.allowed_visibility:
            raise HTTPException(403, "This person cannot add that document.")
        if len(d["text"]) > MAX_DOCUMENT_CHARS:
            raise HTTPException(413, "The document is too long.")
        prev = app().db.one("SELECT matter_id,kind,visibility FROM documents WHERE doc_id=? ORDER BY status='current' DESC, seq DESC", (d["document_id"],))
        if prev and (prev["matter_id"] != d["matter"] or prev["visibility"] not in a.allowed_visibility):  # nobody replaces what they may not read
            raise HTTPException(403, "This person cannot add that document.")
        if "team_internal" not in a.allowed_visibility:  # an outside sender cannot choose how much authority their words carry
            if prev and not (prev["kind"] or "").startswith("client"):
                raise HTTPException(403, "This person cannot replace that document.")
            d = {**d, "kind": "client_message"}
        async with lock:
            try:
                r = await app().ingest_events([d], a, e.policy, llm=make_llm(None))
            except (LLMError, ModelOutage) as err:
                log.warning("model server: %s", err)
                raise HTTPException(503, "The document was saved, but the model server did not answer, so it is not reviewed yet. It will be read with the next question.") from err
        if r["arrivals"][0].get("conflict"):
            raise HTTPException(409, "This version is already on file with different text. The text on file was kept. Send the new text as a new version.")
        return r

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
        rows = app().db.all("SELECT p.id,p.status,p.reviewer,p.decision_note,p.created_at,p.decided_at,a.id action_id,a.intent,a.payload_json,a.sources_json,a.reason,a.priority,a.status action_status FROM actions a LEFT JOIN approvals p ON p.action_id=a.id WHERE "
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

    def challenge_parts(c: ChallengeIn, x_actor: str | None):
        """Judgments are public to everyone here. No matter record can be reached through this route."""
        who(x_actor)
        if app().index is None:
            raise HTTPException(503, "The judgment library is not loaded. Run `vaidh ingest`, then try again.")
        ev = challenge.open_passages(app().index, [p.model_dump() for p in c.evidence])
        if ev is None:
            raise HTTPException(404, "That passage is not in the judgment library.")
        return app().prompts.active("claim_verifier")["content"], app().index, " ".join(c.claim.split()), ev

    @api.get("/api/v1/challenge")
    def challenges(x_actor: str | None = Header(None)):
        who(x_actor)
        return {"examples": challenge.examples(app().index) if app().index else [], "measured": challenge.measured()}

    @api.post("/api/v1/challenge")
    async def challenge_claim(c: ChallengeIn, x_actor: str | None = Header(None)):
        prompt, index, claim, ev = challenge_parts(c, x_actor)
        return await challenge.check(make_llm(12), prompt, index, claim, ev)

    @api.post("/api/v1/challenge/attack")
    async def challenge_attack(c: ChallengeIn, x_actor: str | None = Header(None)):
        prompt, index, claim, ev = challenge_parts(c, x_actor)
        return await challenge.attack(make_llm(60), prompt, index, claim, ev)

    @api.get("/api/v1/prompts")
    def prompts(name: str | None = None, x_actor: str | None = Header(None)):
        who(x_actor)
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
    def eval_runs(x_actor: str | None = Header(None)):
        who(x_actor)
        return [r | {"metrics": json.loads(r.pop("metrics_json"))} for r in app().db.all("SELECT * FROM eval_runs ORDER BY created_at DESC LIMIT 30")]

    # -- story playback for the dashboard -------------------------------------
    def story_view(viewer: Actor) -> dict:
        def names(e):
            shown = (fx["documents"][(d["document_id"], d["version"])] for d in e.get("documents", []))
            return [d["document_id"] + ":" + d["version"] for d in shown if check(viewer, d["org"], d["matter"], d["visibility"])[0]]
        n = app().db.get_state("ui_cursor", 0)
        evs = [{"event_id": e["event_id"], "type": e["type"], "at": e["logical_time"], "documents": names(e), "request_id": e.get("request_id") or e.get("accompanying_request_id")} for e in fx["events"]]
        return {"cursor": n, "total": len(evs), "past": evs[:n]}  # future events are never sent to the client

    @api.get("/api/v1/story")
    def story_state(x_actor: str | None = Header(None)):
        return story_view(who(x_actor))

    @api.post("/api/v1/story/reset")
    async def story_reset(x_actor: str | None = Header(None)):
        viewer = who(x_actor)
        if not viewer.may_execute:
            raise HTTPException(403, "Only the team working on this matter can start over.")
        async with lock:
            db = app().db
            path = db.path
            db.close()
            story.remove_database(Path(path))
            api.state.core = boot(Vaidh(s, db=Database(path), index=api.state.index))
        return story_view(viewer)

    @api.post("/api/v1/story/next")
    async def story_next(policy: Policy = "adaptive", x_actor: str | None = Header(None)):
        """Deliver one event. A request is processed as its own sender; a fault is armed before the write it interrupts.
        The reply shows an answer only to someone who may read everything its sender may read."""
        viewer = who(x_actor)
        async with lock:
            db, n = app().db, app().db.get_state("ui_cursor", 0)
            if n >= len(fx["events"]):
                return story_view(viewer) | {"done": True}
            ev = fx["events"][n]
            nxt = fx["events"][n + 1] if n + 1 < len(fx["events"]) else None
            last = people[db.get_state("ui_actor", fx["workspace"]["active_actor_id"])]
            out: dict = {"event": ev["event_id"], "type": ev["type"]}
            step, involved = 1, []  # involved: the people whose view this event shows
            if ev["type"] == "add_documents":
                involved.append(last)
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
                involved.append(a)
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
                try:
                    r = await app().handle(q["text"], a, extras=ex, llm=make_llm(None))
                finally:  # if no write happened, the fault must not wait for somebody else's
                    app().actions.before_write = app().actions.after_commit = None
                out |= {"actor": a.actor_id, "request": q["text"], "response": r.model_dump(mode="json")}
                if during and during["type"] == "add_documents":
                    out["review"] = await app().ingest_events([fx["documents"][(d["document_id"], d["version"])] for d in during["documents"]], a, policy, during["logical_time"], llm=make_llm(None))
                    if r2 := during.get("accompanying_request_id"):
                        q2 = fx["requests"][r2]
                        involved.append(people[q2["actor_id"]])
                        db.set_state("ui_actor", q2["actor_id"])
                        ex2 = {k: q2[k] for k in ("approval_record", "cited_evidence", "reminder_timing_policy") if k in q2}
                        out["then"] = {"actor": q2["actor_id"], "request": q2["text"], "response": (await app().handle(q2["text"], people[q2["actor_id"]], extras=ex2, llm=make_llm(None))).model_dump(mode="json")}
            app().db.set_state("ui_cursor", n + step)
            if hidden := [p for p in involved if not sees_all_of(viewer, p)]:
                able = [p.name for p in people.values() if all(sees_all_of(p, x) for x in hidden)]
                out = {"event": ev["event_id"], "type": ev["type"], "hidden": True, "asked_by": hidden[0].name, "readers": able}
            return story_view(viewer) | {"result": out}

    @api.get("/")
    def home():
        return FileResponse(STATIC / "index.html")

    api.mount("/static", StaticFiles(directory=STATIC), name="static")
    return api


def memory_row(m) -> dict:
    return {"id": m.id, "matter": m.matter_id, "key": m.key, "content": m.content, "status": m.status, "scope": m.scope, "confidence": m.confidence, "source": f"{m.source_doc_id}:{m.source_version}", "quote": m.metadata.get("quote")}

