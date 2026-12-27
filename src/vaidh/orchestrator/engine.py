"""The application. One `Vaidh.handle()` serves UI, CLI, story replay and experiments.

Trust boundary: the model plans, extracts and writes. Code decides access, evidence, approvals and effects.
"""
import asyncio
import json
import logging
import re
import time
from collections.abc import Callable

from .. import facts
from ..config import Settings, get_settings
from ..db.database import Database, dumps, new_id, now
from ..evaluation.prompt_registry import PromptRegistry
from ..investigation.index import ResearchIndex, stems
from ..investigation.pipeline import Investigator
from ..investigation.verifier import verify_citation
from ..llm.client import BudgetExceeded, LLMClient, LLMError, ModelOutage
from ..memory.learner import Learner
from ..memory.store import MemoryStore
from ..policy import Gate, check
from ..schemas.core import Actor, AgentResponse, Complexity, ExecutionMode, PlanStep, Tier
from ..schemas.memory import Lesson
from ..toolset import build_tools
from ..workflows.approvals import ActionService
from ..workflows.runner import WaitForApproval, WorkflowRunner
from ..workflows.tools import ToolError, Tracer
from ..workflows.watcher import Watcher
from ..workspace import ArtifactStore, DocumentStore
from .estimator import estimate
from .matter_analyst import MatterAnalyst
from .router import make_plan, select_route
from .specialists import Answerer, Coordinator, Drafter, accounts

DISCLAIMER = "Draft research for a lawyer to check. It is not legal advice."
REFUSAL = "I can't open that from here. It is outside what this account may read."
log = logging.getLogger(__name__)
ORCHESTRATIONS = ("single_agent", "fixed_sequential", "fixed_parallel", "adaptive")


_W = r"[A-Z][\w.&'-]*"
CASE_NAME = re.compile(rf"\b(?!(?:Does|Do|Did|Is|Are|Was|Has|Can|Find|In|The|What|Whether|Why|How|Would|Should|Compare|Explain|Summarise|Read)\b){_W}(?:\s+(?:&|of|and|{_W}))*\s+(?:v|vs|versus)\.?\s+{_W}(?:\s+(?:&|of|{_W}))*")


def texts_in(v) -> list[str]:
    """The words inside a JSON value, without its field names."""
    if isinstance(v, dict):
        return [t for x in v.values() for t in texts_in(x)]
    return [t for x in v for t in texts_in(x)] if isinstance(v, list) else [v] if isinstance(v, str) else []


class Run:
    """Everything bound to one request."""

    def __init__(self, app: "Vaidh", actor: Actor, text: str, extras: dict, llm: LLMClient, research_strategy: str, profile: str, gate_enabled: bool):
        self.id, self.app, self.actor, self.text, self.extras, self.llm = new_id("REQ"), app, actor, text, extras, llm
        self.gate, self.tracer = Gate(app.db, actor, self.id), Tracer(app.db, self.id)
        self.matter = actor.allowed_matters[0]
        self.tools = build_tools(app.db, self.gate, self.tracer, app.s, app.index, app.docs, app.memory, app.actions)
        self.tools.fault = app.tool_fault
        self.prompts = app.prompts.active_all()
        self.analyst = MatterAnalyst(app.db, app.docs, app.memory, llm, self.tracer, self.prompts)
        self.watcher = Watcher(app.db, app.docs, app.memory, app.artifacts, app.actions, self.analyst, llm, self.tracer)
        self.coord = Coordinator(app.db)
        self.research_strategy, self.profile, self.gate_enabled = research_strategy, profile, gate_enabled
        self.tier, self.out, self.lessons, self.notes = Tier.REASONING, {}, [], []
        self.status, self.clarify, self.proposals = "success", [], []


class Vaidh:
    def __init__(self, settings: Settings | None = None, db: Database | None = None, index: ResearchIndex | None = None, load_index: bool = True):
        self.s = settings or get_settings()
        self.db = db or Database(self.s.workspace_db)
        self.index = index
        if index is None and load_index and self.s.corpus_db.exists():
            self.index = ResearchIndex(self.s)
        self.docs, self.memory, self.artifacts, self.actions = DocumentStore(self.db), MemoryStore(self.db), ArtifactStore(self.db), ActionService(self.db)
        self.learner, self.prompts = Learner(self.db), PromptRegistry(self.db)
        self.tool_fault: Callable | None = None
        self._bg: LLMClient | None = None

    # -- request entry point --------------------------------------------------
    async def handle(self, text: str, actor: Actor, *, extras: dict | None = None, orchestration: str = "adaptive", research_strategy: str = "adversarial", profile: str = "metadata",
                     gate_enabled: bool = True, max_model_calls: int | None = None, llm: LLMClient | None = None) -> AgentResponse:
        t0 = time.perf_counter()
        llm = llm or LLMClient(self.s, max_calls=max_model_calls or self.s.max_model_calls)
        run = Run(self, actor, text, extras or {}, llm, research_strategy, profile, gate_enabled)
        self.db.insert("requests", {"id": run.id, "query": text, "actor_id": actor.actor_id, "matter_id": run.matter, "status": "running", "created_at": now()})
        self.db.audit(actor.actor_id, "request", {"request_id": run.id, "text": text})
        plan: list[PlanStep] = []
        try:
            if orchestration == "single_agent":
                from .single_agent import run_single
                answer, route = await run_single(run)
            else:
                est = estimate(text, run.extras)
                run.lessons = self.learner.recall(actor.org, text, est["capabilities"] + (["passage", "cited"] if (extras or {}).get("cited_evidence") else []))  # the shape of the input is a signal too
                run.tracer.event("orchestrator", "estimate", {"text": text}, {**est, "lessons": [x["id"] for x in run.lessons]})
                plan, route = await self._plan(run, est, orchestration)
                run.tier = route.tier if orchestration == "adaptive" else Tier.REASONING
                await self._execute(run, plan, parallel=route.mode == ExecutionMode.PARALLEL)
                answer = self._compose(run)
        except BudgetExceeded as e:
            answer, route, run.status = f"I stopped because the {e}. What I have so far is saved in the trace.", None, "abstained"
        except BaseException:  # the caller reports it; the record must not say "running" for ever
            self.db.run("UPDATE requests SET status='failed',latency_ms=? WHERE id=?", ((time.perf_counter() - t0) * 1000, run.id))
            raise
        if plan and run.status == "success" and all("unavailable" in (run.out.get(s.capability) or {}) for s in plan):
            run.status = "failed"
        answer, leaked = self._disclosure_guard(run, answer)
        if leaked:  # the parts behind the answer hold the same text, so nothing of this run is returned or kept with it
            run.status, run.out, run.proposals, run.clarify = "refused", {}, [], []
        u = llm.usage
        u.tool_calls = run.tools.calls
        ms = (time.perf_counter() - t0) * 1000
        resp = AgentResponse(request_id=run.id, status=run.status, answer=answer, sections=json.loads(dumps(run.out)), claims=(run.out.get("legal_research") or {}).get("claims", []), proposals=run.proposals,
                             memory_used=run.out.get("_memory", []), clarifications=run.clarify, route=route.model_dump(mode="json") if route else {}, plan=[p.model_dump() for p in plan], usage=u.model_copy(), latency_ms=round(ms))
        self.db.run("UPDATE requests SET complexity=?,route_mode=?,model_tier=?,status=?,response_json=?,latency_ms=?,tokens_used=?,model_calls=?,tool_calls=? WHERE id=?",
                    (resp.route.get("complexity"), resp.route.get("mode"), resp.route.get("tier"), resp.status, resp.model_dump_json(), ms, u.input_tokens + u.output_tokens, u.model_calls, u.tool_calls, run.id))
        self._save_evidence(run)
        self._learn(run)
        run.tracer.event("orchestrator", "finish", None, {"status": run.status, "usage": u.model_dump()}, latency_ms=ms)
        return resp

    async def _plan(self, run: Run, est: dict, orchestration: str):
        if orchestration in ("fixed_sequential", "fixed_parallel"):
            # Same pipeline for every request: the non-adaptive comparison.
            core = est["capabilities"] if est["complexity"] == Complexity.MATTER_WORKFLOW else ["matter_facts", "legal_research", "draft_brief", "track_followups"] + (["answer_question"] if "answer_question" in est["capabilities"] else [])
            from .router import validate_plan
            steps, defects = validate_plan([{"capability": c, "depends_on": []} for c in core])
            how = "fixed pipeline"
        else:
            steps, defects, how = await make_plan(run.llm, run.prompts["planner"], run.text, est, run.lessons)
            for h in run.lessons:  # lessons change the plan through a closed set of directives
                add = h["directive"].get("add_capability")
                if add in ("check_passage",) and run.extras.get("cited_evidence") and add not in {s.capability for s in steps}:
                    steps.append(PlanStep(id=add, capability=add, reason=f"lesson {h['id']}"))
                if h["directive"].get("research_strategy"):
                    run.research_strategy = h["directive"]["research_strategy"]
        route = select_route(est, steps, "+".join(s.capability for s in steps))
        if orchestration == "fixed_sequential":
            route.mode = ExecutionMode.SEQUENTIAL
        run.tracer.event("orchestrator", "route", {"orchestration": orchestration}, {"mode": route.mode.value, "tier": route.tier.value, "tools": route.tools, "planned_by": how})
        run.tracer.event("orchestrator", "plan", None, {"steps": [s.model_dump() for s in steps], "plan_defects_repaired": defects})
        return steps, route

    async def _execute(self, run: Run, plan: list[PlanStep], parallel: bool) -> None:
        """Run the graph. New input that arrives mid-run reopens only the steps that depend on it."""
        done: set[str] = set()
        seen_docs = {(d["doc_id"], d["version"]) for d in self.docs.list(run.gate)}
        replans = 0
        while len(done) < len(plan):
            ready = [s for s in plan if s.id not in done and set(s.depends_on) <= done]
            batch = ready if parallel else ready[:1]
            ended = await asyncio.gather(*(self._step(run, s) for s in batch), return_exceptions=True)  # wait for all: none may go on working after the answer
            if stop := next((e for e in ended if isinstance(e, BaseException)), None):
                raise stop
            done |= {s.id for s in batch}
            cur = {(d["doc_id"], d["version"]) for d in self.docs.list(run.gate)}
            if cur - seen_docs and replans < 2:
                replans += 1
                redo = {"matter_facts", "draft_brief", "track_followups", "answer_question", "prepare_reminder"} & done
                run.tracer.event("orchestrator", "replan", {"new_input": sorted(cur - seen_docs)}, {"redo": sorted(redo), "kept": sorted(done - redo)})
                done -= redo
                seen_docs = cur

    async def _step(self, run: Run, step: PlanStep) -> None:
        t0, wall = time.perf_counter(), time.time()
        try:
            run.out[step.capability] = await getattr(self, f"_do_{step.capability}")(run)
            st, err = "ok", None
        except ToolError as e:
            run.out[step.capability], st, err = {"unavailable": str(e)}, "error", str(e)
            run.notes.append(f"{step.capability.replace('_', ' ')} could not be completed: {e}")
        except (BudgetExceeded, LLMError, ModelOutage):
            raise
        except Exception as e:  # one broken part must not lose the work of the others; the details go to the log only
            log.exception("request %s, step %s", run.id, step.capability)
            st, err = "error", f"internal error ({type(e).__name__})"
            run.out[step.capability] = {"unavailable": err}
            run.notes.append(f"{step.capability.replace('_', ' ')} could not be completed because of an internal error.")
        run.tracer.event("orchestrator", f"step:{step.capability}", {"depends_on": step.depends_on}, {"keys": sorted((run.out[step.capability] or {}).keys())}, st, err, (time.perf_counter() - t0) * 1000, wall)

    # -- capabilities ---------------------------------------------------------
    async def _do_matter_facts(self, run: Run) -> dict:
        docs = await run.tools.call("list_matter_documents", "matter_analyst")
        for d in docs:
            pend = self.db.one("SELECT processed FROM matter_events WHERE id=?", (f"EV-{d['doc_id']}:{d['version']}",))
            if pend and not pend["processed"]:
                r = await run.watcher.review(run.gate, [(d["doc_id"], d["version"])], "adaptive", threshold=0.0)
                run.proposals += r["proposals"]
            else:
                await run.analyst.process(run.gate, d["doc_id"], d["version"])
        items = self.memory.items(run.gate, run.matter, ("active", "unconfirmed"))
        return {"table": accounts([m for m in items if m.status == "active"]), "documents": docs, "facts": len(items)}

    async def _do_legal_research(self, run: Run) -> dict:
        if self.index is None:
            return {"claims": [], "withheld": [], "stop_reason": "the judgment library is not loaded; run `vaidh ingest`"}
        inv = Investigator(self.index, run.llm, run.tools, run.tracer, strategy=run.research_strategy, profile=run.profile, gate_enabled=run.gate_enabled, tier=run.tier if run.tier == Tier.REASONING else Tier.REASONING, prompts=run.prompts)
        for name in CASE_NAME.findall(run.text):
            if verify_citation(self.index, name)["status"] == "not_found" and not self.db.one("SELECT 1 x FROM matters WHERE id=? AND lower(title)=lower(?)", (run.matter, name)):
                run.notes.append(f"I could not find {name} in the library, and no judgment here cites it. Check that the case exists. Nothing above comes from it.")
        return await inv.run(run.extras.get("research_question") or self._research_question(run), run.extras.get("seed_document_ids"))

    def _research_question(self, run: Run) -> str:
        """A brief request rarely states the legal question; take it from the matter's own contested record."""
        if len(stems(run.text) & {"certif", "certificat", "settlement", "claim", "arbitr", "coerc", "waiver", "limit", "voucher"}) >= 1 or re.search(r"\b(proposition|whether|rule) ", run.text):
            return run.text
        for d in self.docs.list(run.gate):
            t = " ".join(self.docs.read(run.gate, d["doc_id"], d["version"])["text"].split())
            if m := re.search(r"research on whether (.+?)\.", t):
                return f"Investigate the proposition that {facts.unicodedata.normalize('NFKC', m.group(1))}."
        return run.text

    async def _do_check_passage(self, run: Run) -> dict:
        ev = run.extras.get("cited_evidence") or []
        if not ev:
            run.clarify.append("Which passage should I check? Please give the judgment and the exact text.")
            return {"checked": []}
        if self.index is None:
            run.notes.append("The judgment library is not loaded, so I could not check the offered passage. Do not rely on it yet.")
            run.status = "abstained"
            return {"checked": []}
        inv = Investigator(self.index, run.llm, run.tools, run.tracer, prompts=run.prompts)
        from ..investigation.pipeline import proposition_of
        return {"checked": [await inv.check_offered(e, proposition_of(run.text)) for e in ev]}

    async def _do_draft_brief(self, run: Run) -> dict:
        items = self.memory.items(run.gate, run.matter, ("active",))
        table = run.out.get("matter_facts", {}).get("table") or accounts(items)
        research = run.out.get("legal_research")
        prev = self.artifacts.latest(run.gate, "brief", run.matter)
        if not research and prev:  # reuse checked research rather than repeating it
            research = {"claims": prev["content"]["authorities"], "withheld": prev["content"].get("withheld_claims", []), "stop_reason": "reused from the previous version"}
        h = self.memory.get(run.gate, run.matter, "hearing")
        notes = [f"Hearing: {h.content} at {h.metadata.get('time')}, {h.metadata.get('location')} ({h.source_doc_id} {h.source_version})" if h else "No court-confirmed hearing date is on file."]
        if prev:
            ch = self._diff(prev["content"], table)
            notes.append("Changed since version %d: %s" % (prev["version"], "; ".join(ch) or "no fact changed"))
        title = (self.db.one("SELECT title FROM matters WHERE id=?", (run.matter,)) or {}).get("title", run.matter)
        b = await Drafter(run.llm, run.prompts).brief(title, table, research, items, run.coord.open_actions(run.gate, run.matter), notes, run.tier)
        deps = [f"{d['doc_id']}:{d['version']}" for d in self.docs.list(run.gate)]
        vis = [d["visibility"] for d in self.docs.list(run.gate)]
        saved = self.artifacts.save(run.gate, "brief", run.matter, b, deps, vis)
        for a in self.db.all("SELECT id FROM actions WHERE matter_id=? AND intent='update_brief' AND status='proposed'", (run.matter,)):
            self.actions.cancel(run.actor.actor_id, a["id"], f"done: brief version {saved['version']}")
        return b | {"saved": saved}

    @staticmethod
    def _diff(old: dict, table: dict) -> list[str]:
        before = {(r["topic"], p): v for r in old["accounts"] for p, v in r["by_party"].items()}
        return [f"{r['label']} ({p}) {before[(r['topic'], p)]['value']} -> {v['value']} [{v['source']['version']}]" for r in table["rows"] for p, v in r["by_party"].items()
                if (r["topic"], p) in before and before[(r["topic"], p)]["value"] != v["value"]]

    async def _do_track_followups(self, run: Run) -> dict:
        items = [m for m in self.memory.items(run.gate, run.matter) if m.key.startswith("commitment:")]
        return {"commitments": [{"what": m.content, "owner": m.metadata.get("owner"), "due": m.metadata.get("due"), "status": m.metadata.get("status")} for m in items], "open_actions": run.coord.open_actions(run.gate, run.matter)}

    async def _do_prepare_reminder(self, run: Run) -> dict:
        if "team_internal" not in run.actor.allowed_visibility:  # one matter has one reminder, and it belongs to the lawyers
            run.status = "refused"
            run.notes.append("Only the legal team can set or change this matter's reminder. Please ask them.")
            return {"refused": "not on the legal team"}
        pol = run.extras.get("reminder_timing_policy") or self._policy_from_text(run.text)
        if pol:
            self.db.set_state(f"reminder_policy:{run.matter}", {k: pol[k] for k in ("local_time", "calendar_days_before_confirmed_hearing")} | {"owner": pol.get("owner", "nisha")})
        p = run.watcher.reminder(run.gate, run.matter)
        r = self.actions.propose(run.gate, **p)
        unc = [m for m in self.memory.items(run.gate, run.matter, ("unconfirmed",)) if m.key == "hearing"]
        run.proposals.append({"intent": p["intent"], "status": r.get("status"), "action_id": r.get("action_id"), "payload": p["payload"], "sources": p["sources"]})
        if p.get("status") == "needs_clarification":
            run.clarify.append(p["payload"]["question"])
            run.status = "abstained"
        else:
            run.status = "needs_approval"
        return {"proposal": p, "result": r, "ignored_dates": [{"value": m.content, "source": f"{m.source_doc_id}:{m.source_version}", "why": "not a court source"} for m in unc]}

    @staticmethod
    def _policy_from_text(text: str) -> dict | None:
        t = facts.time_of_day(text)
        m = re.search(r"\b(one|1|two|2|three|3)?\s*(?:calendar )?days? (?:immediately )?before", text, re.I)
        return {"local_time": t, "calendar_days_before_confirmed_hearing": {"two": 2, "2": 2, "three": 3, "3": 3}.get((m.group(1) or "1").lower(), 1)} if t and m else None

    async def _do_record_approval(self, run: Run) -> dict:
        rec = run.extras["approval_record"]
        # Review the evidence even though a human approved: the approved hearing must match the court record.
        h = self.memory.get(run.gate, run.matter, "hearing")
        at = rec["payload"].get("hearing_at")
        if h and at and not at.startswith(h.content + (f"T{h.metadata['time']}" if h.metadata.get("time") else "")):
            run.notes.append(f"The approval says the hearing is {at}, but {h.source_doc_id} {h.source_version} says {h.content}.")
        r = self.actions.record_approval(run.actor, rec)
        if r["decision"] == "refused":
            run.status = "refused"
        return r

    async def _do_execute_action(self, run: Run) -> dict:
        rec = run.out["record_approval"]
        if rec.get("decision") != "approved":
            return {"status": "not_executed", "why": rec.get("why")}
        wf = self.runner(run)
        w = wf.start("approved_action", run.matter, rec["action_id"], {"action_id": rec["action_id"], "actor": run.actor.model_dump()})
        w = await wf.run(w["id"])
        st = json.loads(w["state_json"])
        if st.get("result", {}).get("status") == "blocked":
            why = st["result"]["why"]
            run.status = "needs_approval"
            run.notes.append(f"Not executed: {why}. The earlier approval no longer applies.")
            if "changed" in why:  # refresh facts and offer a revised proposal in the same turn
                await self._do_matter_facts(run)
                if self.db.get_state(f"reminder_policy:{run.matter}"):
                    p = run.watcher.reminder(run.gate, run.matter)
                    r = self.actions.propose(run.gate, **p)
                    run.proposals = [x for x in run.proposals if x.get("action_id") != r.get("action_id")]
                    run.proposals.append({"intent": p["intent"], "status": r.get("status"), "action_id": r.get("action_id"), "payload": p["payload"], "sources": p["sources"]})
        if "unknown" in st and "result" not in st:
            run.status = "needs_check"
            return {"workflow_id": w["id"], "workflow_status": w["status"], "status": "unknown", "why": st["unknown"]}
        return {"workflow_id": w["id"], "workflow_status": w["status"], **st.get("result", {}), "confirmed": st.get("confirmed")}

    async def _do_check_status(self, run: Run) -> dict:
        await self.runner(run).resume_all()  # finish anything a crash interrupted, using the ledger
        s = run.coord.status(run.gate, run.matter, run.text)
        for x in s["saved"]:
            await run.tools.call("check_receipt", "coordinator", action_id=x["action_id"])
        return s

    async def _do_client_status(self, run: Run) -> dict:
        items = self.memory.items(run.gate, run.matter)
        upd = [{"text": " ".join(re.sub(r"(?s)^.*?Subject:[^\n]*\n", "", d["text"]).split()), "source": f"{d['doc_id']}:{d['version']}"} for x in self.docs.list(run.gate) if x["kind"] == "client_message"
               and (d := self.docs.read(run.gate, x["doc_id"], x["version"])) and stems(run.text) & stems(d["text"])]
        return {"owed": run.coord.own_items(run.gate, items), "updates": upd}

    async def _do_open_artifact(self, run: Run) -> dict:
        """Any artifact or note named in the request is opened through the gate, or refused without confirming it exists."""
        low, opened = run.text.lower(), []
        kinds = {r["kind"] for r in self.db.all("SELECT DISTINCT kind FROM artifacts")}
        for k in kinds:
            if k in low or (k == "brief" and re.search(r"draft|brief", low)):
                for r in self.db.all("SELECT DISTINCT matter_id m FROM artifacts WHERE kind=?", (k,)):
                    if r["m"] in run.actor.allowed_matters or len(run.actor.allowed_matters) and k in low:
                        if a := self.artifacts.latest(run.gate, k, r["m"]):
                            opened.append({"kind": k, "version": a["version"], "text": Drafter.render(a["content"]) if k == "brief" else dumps(a["content"])})
        if "private" in low and "lawyer_private" in run.actor.allowed_visibility:
            opened += [{"kind": "private note", "version": 1, "text": m.content} for m in self.memory.items(run.gate, run.matter) if m.scope == "lawyer_private"]
        if not opened:
            self.db.insert("access_log", {"request_id": run.id, "actor_id": run.actor.actor_id, "resource": "requested artifact", "matter_id": None, "visibility": None, "decision": "refused", "reason": "not readable by this actor", "created_at": now()})
        return {"opened": opened, "refused": not opened}

    async def _do_review_changes(self, run: Run) -> dict:
        w, a = run.gate.sql()
        changes = self.db.all(f"SELECT key,content,status,source_doc_id,source_version,superseded_by FROM memories WHERE {w % 'scope'} AND status IN ('superseded','stale') AND memory_type='semantic'", a)
        cur = {m.id: m for m in self.memory.items(run.gate, run.matter)}
        ch = [{"what": c["key"], "from": c["content"], "to": cur[c["superseded_by"]].content if c["superseded_by"] in cur else (m.content if (m := self.memory.get(run.gate, run.matter, c["key"])) else None), "source": f"{c['source_doc_id']}:{c['source_version']}"} for c in changes]
        claims = self.db.all(f"SELECT DISTINCT claim_text,verification_status,confidence FROM evidence_records WHERE matter_id=? AND visibility IN ({','.join('?' * len(run.actor.allowed_visibility))})", [run.matter, *run.actor.allowed_visibility])
        return {"changes": [c for c in ch if c["from"] != c["to"]], "claims": claims, "saved": run.coord.status(run.gate, run.matter, "")["saved"], "attention": run.coord.open_actions(run.gate, run.matter)
                + [{"intent": m.key, "status": m.metadata["status"], "reason": m.content} for m in self.memory.items(run.gate, run.matter) if m.metadata.get("status") in ("open", "held")]}

    async def _do_answer_question(self, run: Run) -> dict:
        ans = Answerer(self.db, self.memory, run.llm, run.prompts)
        pack, items = ans.pack(run.gate, run.matter, run.text, self.s.context_budget_tokens, [x["strategy"] for x in run.lessons])
        r = (await ans.ask(pack, [run.text], run.tier))[0]
        run.out["_memory"] = [{"id": m.id, "key": m.key, "content": m.content, "status": m.status, "source": f"{m.source_doc_id}:{m.source_version}"} for m in items if m.id in pack.included]
        run.tracer.event("context_engine", "pack", {"budget": self.s.context_budget_tokens}, {"tokens": pack.tokens, "of": pack.original_tokens, "dropped": len(pack.dropped)})
        if r["answer"].lower() == "unknown":
            run.status = "abstained"
            run.clarify.append("The permitted records do not answer this. Which document should I look at, or who can confirm it?")
        used = [m for m in items if facts.norm(m.content) in facts.norm(r["answer"]) or facts.norm(r["answer"]) in facts.norm(m.content)]
        rows = accounts([m for m in items if m.status == "active"])["rows"]
        split = [x for x in rows if x["status"] == "contested" and any(m.key.split(":")[-1] == x["topic"] for m in used)]
        return r | {"sources": [f"{m.source_doc_id}:{m.source_version}" for m in used[:3]], "contested": [{"label": x["label"], "by_party": {p: v["value"] for p, v in x["by_party"].items()}} for x in split]}

    async def _do_ask_clarification(self, run: Run) -> dict:
        run.status = "abstained"
        run.clarify.append("What should I produce, and for which matter or document?")
        return {}

    # -- durable execution ----------------------------------------------------
    def runner(self, run: Run | None = None) -> WorkflowRunner:
        def recheck(state):
            a, why = self.actions.validate(Actor(**state["actor"]), state["action_id"])
            return {"precheck": why or "ok"}
        def write(state):
            actor = Actor(**state["actor"])
            r = self.actions.execute(actor, state["action_id"])  # ledger lookup first, so a rerun cannot duplicate
            return {"result": {k: v for k, v in r.items() if k != "payload"}}
        def confirm(state):
            rec = self.actions.receipt(state["action_id"])
            if state["result"]["status"] in ("committed", "already_done") and not rec:
                raise ToolError("the ledger has no receipt")
            return {"confirmed": bool(rec)}
        def prepare(state):
            return {"payload": json.loads(self.db.one("SELECT payload_json FROM actions WHERE id=?", (state["action_id"],))["payload_json"])}
        def wait(state):
            a = self.db.one("SELECT status FROM actions WHERE id=?", (state["action_id"],))
            if a["status"] == "proposed":
                raise WaitForApproval(state["action_id"])
            if a["status"] not in ("approved", "executed"):
                raise ToolError(f"action was {a['status']}")
            return {}
        return WorkflowRunner(self.db, {"approved_action": [("check approval and sources", recheck, None), ("commit once", write, None), ("confirm in ledger", confirm, None)],
                                        "proposal_to_action": [("prepare", prepare, None), ("human approval", wait, None), ("commit once", write, None), ("confirm in ledger", confirm, None)]})

    async def decide(self, approver: Actor, approval_id: str, approve: bool, note: str = "") -> dict:
        """UI/CLI decision: record it, then run the durable workflow for that action."""
        wf = self.runner()
        with self.db.tx():  # the decision and its workflow are saved together, so a crash cannot leave an approval that nothing carries out
            r = self.actions.decide(approver, approval_id, approve, note)
            if r["decision"] != "approved":
                return r
            a = self.db.one("SELECT matter_id,payload_json FROM actions WHERE id=?", (r["action_id"],))
            if "operation" not in json.loads(a["payload_json"]):
                return r | {"note": "internal work item; no external effect"}
            w = wf.start("proposal_to_action", a["matter_id"], r["action_id"], {"action_id": r["action_id"], "actor": approver.model_dump()})
        w = await wf.run(w["id"])
        return r | {"workflow": w["id"], "workflow_status": w["status"], "result": json.loads(w["state_json"]).get("result")}

    # -- events ---------------------------------------------------------------
    async def ingest_events(self, docs: list[dict], observer: Actor, policy: str = "adaptive", at: str | None = None, llm: LLMClient | None = None) -> dict:
        """Documents arrive; the chosen policy decides whether to review them now."""
        run = Run(self, observer, "[document arrival]", {}, llm or LLMClient(self.s, max_calls=self.s.max_model_calls), "adversarial", "metadata", True)
        got = [run.watcher.arrive(d, at) for d in docs]
        # Includes a document that slipped in during a write: recorded, but not reviewed yet.
        fresh = [(r["doc_id"], r["version"]) for r in got if (e := self.db.one("SELECT processed FROM matter_events WHERE id=?", (f"EV-{r['ref']}",))) and not e["processed"]]
        try:
            res = await run.watcher.review(run.gate, fresh, policy)
        except BudgetExceeded as e:  # what is already reviewed is saved; the rest stays marked as unread
            res = {"policy": policy, "decisions": [], "proposals": [], "alerts": [], "incomplete": f"The review stopped because the {e}. The documents are saved and will be read with the next question."}
        return res | {"request_id": run.id, "arrivals": got, "usage": run.llm.usage.model_dump()}

    # -- output ---------------------------------------------------------------
    def _compose(self, run: Run) -> str:
        o, out = {k: v for k, v in run.out.items() if not (isinstance(v, dict) and "unavailable" in v)}, []
        if x := o.get("record_approval"):
            e = o.get("execute_action", {})
            if x["decision"] == "refused":
                out.append("This account may not approve that action.")
            elif e.get("status") in ("committed", "already_done"):
                p = self.actions.receipt(x["action_id"])["payload"]
                out.append(f"Saved once: {p.get('title') or p.get('operation')}, {p.get('remind_at') or p.get('due') or ''}. Receipt confirmed in the ledger.")
            elif e.get("status") == "unknown":
                out.append("The approved action was sent, but no confirmation came back. Do not repeat it. Ask whether it was saved and I will read the ledger.")
            else:
                out.append("The approved action was not executed.")
        if (x := o.get("prepare_reminder")) and "proposal" in x:
            p = x["proposal"]["payload"]
            if "question" in p:
                out.append(p["question"])
            else:
                src = x["proposal"]["sources"][0]
                out.append(f"Use the court notice ({src['document_id']} {src['version']}): hearing {p['hearing_at'][:10]}{' at ' + p['hearing_at'][11:16] + ' IST' if len(p['hearing_at']) > 10 else ', no time stated'}, {p.get('location') or 'room not stated'}.")
                out.append(f"Proposed reminder for {p['owner'].capitalize()}: {p['remind_at'][:10]} at {p['remind_at'][11:16]} IST. It needs approval before it is saved.")
            out += [f"Not used: {i['value']} from {i['source']} ({i['why']})." for i in x["ignored_dates"]]
        if x := o.get("check_status"):
            out += [f"Yes. {s['intent'].replace('_', ' ').capitalize()} is saved once ({s['payload'].get('remind_at') or s['payload'].get('due') or ''}, committed {s['committed_at'][:19]} UTC). Do not create another." for s in x["saved"]]
            if not x["saved"]:
                out.append("No. Nothing has been saved for this yet.")
            out += [f"An earlier {s['intent'].replace('_', ' ')} was withdrawn and never saved, because its source changed." if s["status"] == "stale" else f"Not saved: {s['intent'].replace('_', ' ')} ({s['status'].replace('_', ' ')})." for s in x["not_saved"]]
        if x := o.get("client_status"):
            out += [f"You agreed to: {i['item']}." for i in x["owed"]] or ["You have no agreed item outstanding in the records shared with you."]
            out += [f"Latest update on file: {u['text']}" for u in x["updates"][-1:]]
        if x := o.get("open_artifact"):
            out += [f"{a['kind'].capitalize()}, version {a['version']}:\n{a['text']}" for a in x["opened"]]
            if x["refused"]:
                out.append(REFUSAL if not o.get("client_status") else "I can't share the other material you asked for. It is outside what this account may read. Please ask the lead lawyer.")
                if len(run.out) == 1:
                    run.status = "refused"
        if x := o.get("check_passage"):
            for c in x["checked"]:
                out.append(f"The offered passage from {c.get('title', c['document_id'])} {'supports the claim' if c['verdict'] == 'supports' else 'does not support the claim'}: {c['why']}." + (f' It reads: "{c["quote"]}"' if c.get("quote") else ""))
        if x := o.get("draft_brief"):
            out.append(Drafter.render(x))
        elif (x := o.get("legal_research")) and "claims" in x:
            out += [f"[{c['status']}, {c['stance']}] {c['text']} " + "; ".join(f"({e['title'][:48]}, {e['citation']}, chars {e['start']}-{e['end']})" for e in c["evidence"]) for c in x["claims"]] or ["The library did not yield a claim that passed checking, so I am not stating a position."]
            out.append(f"Stopped because: {x['stop_reason']}.")
            if not x["claims"] and not (o.get("matter_facts") or {}).get("table", {}).get("rows"):
                run.status = "abstained"
        if x := o.get("review_changes"):
            out.append("What changed:\n" + ("\n".join(f"- {c['what']}: {c['from']} -> {c['to']}" for c in x["changes"]) or "- nothing"))
            out.append("Research claims checked:\n" + ("\n".join(f"- [{c['verification_status']}] {c['claim_text']}" for c in x["claims"]) or "- none"))
            out.append("Actually saved:\n" + ("\n".join(f"- {s['intent']}: {s['payload'].get('remind_at') or s['payload'].get('due')}" for s in x["saved"]) or "- nothing"))
            out.append("Needs attention:\n" + ("\n".join(f"- [{a['status']}] {a['intent'].replace('_', ' ')}: {a['reason']}" for a in x["attention"]) or "- nothing"))
        if x := o.get("answer_question"):
            out += [f"The parties disagree on this. {c['label']}: " + "; ".join(f"{p}: {v}" for p, v in c["by_party"].items()) + "." for c in x.get("contested", [])]
            out.append(x["answer"] + (f" ({', '.join(dict.fromkeys(x['sources']))})" if x["sources"] else "") if x["answer"].lower() != "unknown" else "The records I may read do not confirm this.")
        if (x := o.get("track_followups")) and not o.get("draft_brief"):
            out.append("Follow-ups:\n" + ("\n".join(f"- {c['what']}" for c in x["commitments"]) or "- none agreed"))
        shown = {"draft_brief", "answer_question", "track_followups", "prepare_reminder", "review_changes", "client_status", "record_approval", "check_status"} & set(o)
        if (not out or not shown) and (x := o.get("matter_facts")) and "table" in x:
            out.insert(0, "\n".join(f"- {r['label']} [{r['status']}]: " + "; ".join(f"{p}: {v['value']}" for p, v in r["by_party"].items()) for r in x["table"]["rows"]) or "No readable record contains party statements.")
        for p in run.proposals:
            if p.get("payload") and not o.get("prepare_reminder") and "remind_at" in p["payload"]:
                out.append(f"Revised proposal for fresh approval: reminder {p['payload']['remind_at'][:16]} IST for the hearing on {p['payload']['hearing_at'][:16]}.")
        out += run.notes + run.clarify
        if {"legal_research", "check_passage", "draft_brief"} & set(o):
            out.append(DISCLAIMER)
        return "\n".join(dict.fromkeys(out)) or "I could not complete this request."

    def _disclosure_guard(self, run: Run, answer: str) -> tuple[str, bool]:
        """Last line of defence: no long phrase or private reference from a record this actor cannot read may leave,
        in the answer or in the parts that travel with it."""
        def grams(texts) -> set:
            words = (re.findall(r"[a-z0-9-]+", facts.norm(t)) for t in texts)
            return {" ".join(w[i:i + 7]) for w in words for i in range(len(w) - 6)}
        codes = re.compile(r"\b[A-Z]{1,3}-[A-Z]{4,}-\d+\b")
        def named(texts) -> set:
            return {c for t in texts for c in codes.findall(t)}
        rows = [([r["text"]], r["org"], r["matter_id"], r["visibility"]) for r in self.db.all("SELECT text,org,matter_id,visibility FROM documents")]
        rows += [([r["content"]], r["org"], r["matter_id"], r["scope"]) for r in self.db.all("SELECT content,org,matter_id,scope FROM memories WHERE memory_type='semantic' AND status!='deleted'")]
        rows += [(texts_in(json.loads(r["content_json"])), r["org"], r["matter_id"], r["visibility"]) for r in self.db.all("SELECT content_json,org,matter_id,visibility FROM artifacts")]
        blocked = [r[0] for r in rows if not check(run.actor, *r[1:])[0]]
        if not blocked:
            return answer, False
        said = [answer, *texts_in(json.loads(dumps([run.out, run.proposals, run.clarify])))]
        allowed = [t for r in rows if check(run.actor, *r[1:])[0] for t in r[0]] + [run.text]
        fresh, fresh_codes = grams(said) - grams(allowed), named(said) - named(allowed)
        if any(grams(t) & fresh or named(t) & fresh_codes for t in blocked):
            self.db.audit(run.actor.actor_id, "disclosure_blocked", {"request_id": run.id})
            run.tracer.event("disclosure_guard", "blocked", None, None, "blocked")
            return REFUSAL, True
        return answer, False

    def _save_evidence(self, run: Run) -> None:
        r = run.out.get("legal_research") or {}
        for c in r.get("claims", []) + [{"text": w["text"], "status": w["status"], "confidence": 0, "evidence": [], "checks": w["checks"]} for w in r.get("withheld", [])]:
            for e in c["evidence"] or [{}]:
                self.db.insert("evidence_records", {"id": new_id("EVD"), "request_id": run.id, "claim_text": c["text"], "doc_id": e.get("document_id"), "source_version": e.get("source_version"), "start": e.get("start"), "end": e.get("end"),
                                                    "quote": e.get("quote"), "citation": e.get("citation"), "verification_status": c["status"], "confidence": c["confidence"], "conflict_flag": int(c.get("conflict", False)),
                                                    "matter_id": run.matter, "checks_json": dumps(c["checks"])})

    def _learn(self, run: Run) -> None:
        """Turn checked outcomes into strategies. Deterministic: the model never writes its own lessons."""
        cand = []
        for c in (run.out.get("check_passage") or {}).get("checked", []):
            if c["verdict"] == "rejected" and c.get("checks", {}).get("outcome_only"):
                cand.append(Lesson(signature=["authority", "passage", "cited", "support", "check_passage"], failure_mode="irrelevant_citation", source_request=run.id, verified_by="span and role check",
                                   strategy="Open an offered passage before using it; a paragraph that only records who won the appeal supports no rule. Then search for the contrary position.",
                                   directive={"add_capability": "check_passage", "research_strategy": "adversarial"}))
        if (run.out.get("execute_action") or {}).get("status") == "blocked" and "changed" in run.out["execute_action"]["why"]:
            cand.append(Lesson(signature=["approved", "reminder", "action", "execute_action"], failure_mode="stale_approval", source_request=run.id, verified_by="source version check at write time",
                               strategy="Re-read the source version immediately before a write; an approval covers only the version it names.", directive={"recheck_sources": True}))
        for lesson in cand:
            r = self.learner.admit(lesson, run.actor.org)
            run.tracer.event("learner", "lesson", lesson.model_dump(), r)
