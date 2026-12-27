"""Autonomous legal investigation with four selectable strategies. Verification runs inside each one."""
import asyncio
import re
import time

from ..llm.client import BudgetExceeded, LLMClient
from ..prompts import DEFAULTS
from ..schemas.core import Tier
from ..schemas.evidence import Claim, EvidenceSpan, Verdict
from ..workflows.tools import ToolError, ToolRegistry, Tracer
from .extractor import plan_issues, write_findings
from .index import CUES, ResearchIndex, stems
from .verifier import CONDITIONAL, UNIVERSAL, contradictions, rule_checks, verify

STRATEGIES = {
    "single_pass": "one retrieval on the question, then findings and checks",
    "iterative": "model-planned issues, one retrieval round per issue, stop when a round adds little",
    "citation_graph": "start from the best or offered lead and follow resolvable citations",
    "adversarial": "iterative + citations + a search for the strongest contrary passages; a contradiction reopens the enquiry",
}


def proposition_of(question: str) -> str:
    """The sentence under test, without the surrounding instructions."""
    m = re.search(r"\b(?:proposition|argues?|claims?|says|contends?|whether it is right|view) that (.+?)(?:[.?]\s|[.?]$|$)", question, re.S)
    p = m.group(1) if m else re.split(r"(?<=[.?])\s", question.strip())[0]
    p = p.strip().rstrip("?.").strip()
    if not p:  # nothing but punctuation before the first break
        p = question.strip(" ?.\n\t") or "The question as asked"
    return p[0].upper() + p[1:] + "."


def stance_of(prop: str, claim: Claim) -> str:
    """Against an absolute proposition, polarity can be read from the wording; small models label it unreliably."""
    if not UNIVERSAL.search(prop):
        return claim.stance
    if re.search(r"\b(not|no longer|nor|neither|merely|without)\b", claim.text, re.I) and not re.search(r"cannot (?:thereafter|subsequently)|not (?:make|raise|claim)|no (?:further|dispute|claim)", claim.text, re.I):
        return "opposes"
    return "qualifies" if CONDITIONAL.search(claim.text) or re.search(r"voluntar", claim.text, re.I) else "supports"


class Investigator:
    name = "legal_researcher"

    def __init__(self, index: ResearchIndex, llm: LLMClient, tools: ToolRegistry, tracer: Tracer, *, strategy: str = "adversarial", profile: str = "metadata", gate_enabled: bool = True,
                 tier: Tier = Tier.REASONING, prompts: dict | None = None, max_passages: int = 9):
        assert strategy in STRATEGIES
        self.ix, self.llm, self.tools, self.tracer = index, llm, tools, tracer
        self.strategy, self.profile, self.gate_enabled, self.tier = strategy, profile, gate_enabled, tier
        self.prompts, self.max_passages = prompts or DEFAULTS, max_passages
        self.pool: dict[tuple, EvidenceSpan] = {}
        self.log: list[dict] = []

    # -- evidence gathering ---------------------------------------------------
    def _add(self, spans: list[EvidenceSpan], via: str) -> int:
        n = 0
        for s in spans:
            k = (s.document_id, s.start)
            if k not in self.pool:
                s.ref = f"E{len(self.pool) + 1}"
                self.pool[k] = s
                n += 1
        self.log.append({"enquiry": via, "new_passages": n, "documents": sorted({s.document_id for s in spans})})
        return n

    async def _gather(self, query: str, via: str, k: int = 5, docs: list[str] | None = None, direction: str | None = None) -> int:
        try:
            if docs is None:
                hits = await self.tools.call("search_judgments", self.name, query=query, profile=self.profile, k=8)
                docs = list(dict.fromkeys(h["document_id"] for h in hits))[:4]
            spans = await self.tools.call("find_passages", self.name, query=query, document_ids=docs, k=k, direction=direction, exclude=list(self.pool)) if docs else []
        except ToolError as e:
            self.log.append({"enquiry": via, "unavailable": str(e)})
            return 0
        return self._add([EvidenceSpan(**s) if isinstance(s, dict) else s for s in spans], via)

    async def _follow_citations(self, seeds: list[str], query: str, depth: int = 2) -> list[dict]:
        seen, frontier, edges = set(seeds), list(seeds), []
        for _ in range(depth):
            nxt = []
            for d in frontier:
                try:
                    cited = await self.tools.call("follow_citations", self.name, document_id=d)
                except ToolError as e:
                    self.log.append({"enquiry": f"citations of {d}", "unavailable": str(e)})
                    continue
                for c in cited:
                    t = c["resolved_document_id"]
                    edges.append({"from": d, "cited": c["cited"], "to": t, "status": "resolved" if t else "not in library"})
                    if t and t not in seen:
                        seen.add(t)
                        nxt.append(t)
            if not nxt:
                break
            await self._gather(query, f"cited authorities {nxt}", k=6, docs=nxt)
            frontier = nxt
        return edges

    # -- main loop ------------------------------------------------------------
    async def run(self, question: str, seeds: list[str] | None = None, offered: dict | None = None) -> dict:
        t0, edges, issues, stop, reopened = time.perf_counter(), [], [], "", []
        prop = proposition_of(question)
        offered_check = await self.check_offered(offered, prop) if offered else None
        try:
            if self.strategy == "single_pass":
                await self._gather(prop, "the question as asked", k=self.max_passages)
                stop = "single retrieval by design"
            elif self.strategy == "citation_graph":
                if not seeds:
                    hits = await self.tools.call("search_judgments", self.name, query=prop, profile=self.profile, k=3)
                    seeds = [hits[0]["document_id"]] if hits else []
                await self._gather(prop, f"lead {seeds}", k=4, docs=seeds)
                edges = await self._follow_citations(seeds, prop)
                stop = "no further citation resolves inside the library"
            else:
                issues = await plan_issues(self.llm, self.prompts["issue_planner"], question, self.tier)
                self.tracer.event(self.name, "enquiry_plan", {"question": question}, issues)
                if seeds:
                    await self._gather(prop, f"offered lead {seeds}", k=3, docs=seeds)
                for i in issues:
                    gain = await self._gather(f"{i['query']} {i['issue']}", i["issue"], k=4)
                    if gain == 0:
                        stop = "last enquiry added no new passage"
                stop = stop or "all planned issues searched"
                if self.strategy == "adversarial":
                    docs = [d for d, _ in self.pool]
                    top = max(set(docs), key=docs.count) if docs else None
                    if top:
                        edges = await self._follow_citations([top], prop, depth=1)
                    bare = UNIVERSAL.sub("", prop)
                    await self._gather(bare, "why the proposition may be wrong", k=3, direction="limits")
                    await self._gather(bare, "when the proposition does hold", k=3, direction="holds")
            claims = await self._findings(prop)
            pairs = contradictions(claims)
            if self.strategy == "adversarial":
                live = [c for c in claims if c.status in (Verdict.VERIFIED, Verdict.HEDGED)]
                sides = {c.stance for c in live}
                missing = "holds" if not sides & {"supports", "qualifies"} else "limits" if "opposes" not in sides else None
                if pairs or missing or not live:
                    why = "no finding survived checking" if not live else "accepted findings conflict" if pairs else f"nothing yet shows {'when the proposition holds' if missing == 'holds' else 'why it may be wrong'}"
                    d = missing or "holds"
                    gain = await self._gather(UNIVERSAL.sub("", prop), f"reopened: {why}", k=4, direction=d)
                    before = len(live)
                    claims = _merge(claims, await self._findings(prop, focus=d))
                    after = sum(c.status in (Verdict.VERIFIED, Verdict.HEDGED) for c in claims)
                    pairs = contradictions(claims)
                    reopened.append({"why": why, "new_passages": gain, "findings_before": before, "findings_after": after})
                    stop = "reopened once; both directions examined" if after > before else f"reopened ({why}); the library gave nothing further that passed checking"
        except BudgetExceeded as e:
            stop = f"stopped: {e}"
            claims = locals().get("claims") or [Claim(text=s.quote, evidence=[s], stance="qualifies", status=Verdict.HEDGED, confidence=0.4, checks={"note": "extract only; budget ended before analysis"}) for s in list(self.pool.values())[:3]]
            pairs = []
        published = [c for c in claims if c.status in (Verdict.VERIFIED, Verdict.HEDGED)]
        res = {"question": question, "proposition": prop, "strategy": self.strategy, "profile": self.profile, "issues": issues, "enquiries": self.log, "offered_check": offered_check,
               "claims": [c.model_dump(mode="json") for c in published], "withheld": [{"text": c.text, "status": c.status.value, "checks": c.checks} for c in claims if c not in published],
               "contradictions": pairs, "reopened": reopened, "citations": edges, "stop_reason": stop, "evidence_pool": [s.model_dump(mode="json") for s in self.pool.values()],
               "sufficient": any(c.status == Verdict.VERIFIED for c in published), "latency_ms": round((time.perf_counter() - t0) * 1000)}
        self.tracer.event(self.name, "investigation_done", {"question": question, "strategy": self.strategy}, {"published": len(published), "withheld": len(res["withheld"]), "stop": stop, "reopened": reopened})
        return res

    async def _findings(self, prop: str, focus: str | None = None) -> list[Claim]:
        spans = sorted(self.pool.values(), key=lambda s: -s.score)
        if focus:  # second pass: passages not yet used that speak to the missing side
            used = getattr(self, "_used", set())
            spans = sorted((s for s in spans if s.ref not in used and CUES[focus].search(s.quote)), key=lambda s: -len(CUES[focus].findall(s.quote)) * s.score)
        spans = _balance(spans, 5 if focus else self.max_passages)
        self._used = getattr(self, "_used", set()) | {s.ref for s in spans}
        if not spans:
            return []
        ask = prop + ({"holds": " Focus: under what conditions is this true?", "limits": " Focus: why might this be wrong?"}[focus] if focus else "")
        claims = await write_findings(self.llm, self.prompts["finding_writer"], ask, spans, self.tier)
        turn = asyncio.Semaphore(3)  # side by side, but few enough for a free tier

        async def check(c):
            c.stance = stance_of(prop, c)
            async with turn:
                return await verify(self.llm, self.prompts["claim_verifier"], self.ix, c, self.tier, self.gate_enabled)
        out = list(await asyncio.gather(*map(check, claims)))
        for c in out:
            self.tracer.event("evidence_verifier", "check_claim", {"claim": c.text, "evidence": [e.ref for e in c.evidence]}, {"status": c.status.value, "confidence": c.confidence, **c.checks})
        return out

    # -- single checks --------------------------------------------------------
    async def check_offered(self, offered: dict, proposition: str) -> dict:
        """Someone offered a passage for a proposition: does it exist, and does it say that?"""
        r = self.ix.read(offered["document_id"], offered["start"], offered["end"], offered.get("source_version", "clean_v1"))
        if r is None:
            return {"verdict": "rejected", "why": "the passage cannot be opened in that source version", **offered}
        ev = [EvidenceSpan(ref="P1", document_id=r["document_id"], source_version="clean_v1", start=offered["start"], end=offered["end"], quote=r["text"], title=r["title"], role=r["roles"][0] if len(r["roles"]) == 1 else "NONE")]
        c = await verify(self.llm, self.prompts["claim_verifier"], self.ix, Claim(text=proposition, evidence=ev), self.tier, self.gate_enabled)
        subject = " ".join((self.ix.unit("abstractive_summaries", r["document_id"])["data"].get("text") or "").split()[:28])
        about = len(stems(proposition) & stems(self.ix.full_text(r["document_id"]))) / max(1, len(stems(proposition)))
        ok = c.status == Verdict.VERIFIED
        out = {"verdict": "supports" if ok else "rejected", "document_id": r["document_id"], "title": r["title"], "quote": r["text"], "status": c.status.value, "checks": c.checks, "case_subject_generated_summary": subject,
               "why": "the passage supports the proposition" if ok else ("the passage only records the outcome of the appeal; it states no rule on the point" if c.checks["outcome_only"] else "the passage does not support the proposition as worded")
               + ("" if about > 0.6 else "; the judgment is about a different subject")}
        self.tracer.event("evidence_verifier", "check_offered_passage", offered, out)
        return out

    async def judge(self, claim: str, k: int = 4) -> dict:
        """Accept, reject or stay uncertain on one claim using this strategy's evidence pool."""
        q = stems(claim)
        def rel(s):
            return len(q & stems(s.quote)) * (1.2 if s.role in ("RATIO", "ANALYSIS", "PRE_RELIED") else 0.8) - len(s.quote) / 1500
        ev = sorted(self.pool.values(), key=rel, reverse=True)[:k]
        c = Claim(text=claim, evidence=ev, checks=rule_checks(claim, ev))
        c = await verify(self.llm, self.prompts["claim_verifier"], self.ix, c, self.tier, self.gate_enabled)
        decision = "accept" if c.status == Verdict.VERIFIED or (c.status == Verdict.HEDGED and c.checks.get("model_verdict") == "supported" and not c.checks["universal_claim"]) else "uncertain" if c.status in (Verdict.HEDGED, Verdict.HUMAN_REVIEW) else "reject"
        return {"claim": claim, "decision": decision, "status": c.status.value, "checks": c.checks, "evidence": [e.ref for e in ev]}


def _balance(spans: list[EvidenceSpan], n: int) -> list[EvidenceSpan]:
    """Round-robin across judgments so one long case cannot crowd out the others."""
    by: dict[str, list] = {}
    for s in spans:
        by.setdefault(s.document_id, []).append(s)
    out = []
    while len(out) < n and any(by.values()):
        for d in list(by):
            if by[d] and len(out) < n:
                out.append(by[d].pop(0))
    return out


def _merge(a: list[Claim], b: list[Claim]) -> list[Claim]:
    return a + [y for y in b if all(len(stems(x.text) & stems(y.text)) / max(1, len(stems(y.text))) < 0.75 for x in a)]
