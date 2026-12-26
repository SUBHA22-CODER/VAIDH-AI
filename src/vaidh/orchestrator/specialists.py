"""Specialists. Each owns one responsibility, its own inputs and outputs, and a measurable result.

MatterAnalyst (matter_analyst.py)  documents -> typed facts
Investigator  (investigation/)     question  -> checked findings
Drafter                            facts + findings -> brief, with a checked narrative
Coordinator                        facts + approvals -> proposals, receipts, status
Answerer                           context pack -> short grounded answers
"""
import json
import re

from .. import facts
from ..db.database import Database
from ..llm.client import LLMClient
from ..memory.compressor import build_context, render_fact
from ..memory.retriever import recall
from ..memory.store import MemoryStore
from ..policy import Gate
from ..prompts import DEFAULTS
from ..schemas.core import Tier
from ..schemas.memory import ContextPack, MemoryItem

ANSWER_SCHEMA = {"type": "object", "properties": {"answers": {"type": "array", "items": {"type": "object", "properties": {"q": {"type": "integer"}, "a": {"type": "string", "maxLength": 160}},
                 "required": ["q", "a"], "additionalProperties": False}}}, "required": ["answers"], "additionalProperties": False}
OVERSTATE = re.compile(r"\b(proves?|proven|established that|it is clear|undisputed|definitely|certainly)\b", re.I)
LABEL = {"invoice_amount": "Invoice amount", "amount_received": "Amount received", "amount_unpaid": "Amount unpaid", "payment_status": "Payment position", "payment_date": "Payment date", "payment_reference": "Payment reference",
         "certificate_date": "Certificate date", "certificate_voluntariness": "How the certificate was signed"}


def ref(m: MemoryItem) -> dict:
    return {"document_id": m.source_doc_id, "version": m.source_version, "quote": " ".join(m.metadata.get("quote", "").split()), "start": m.metadata.get("start"), "end": m.metadata.get("end")}


def accounts(items: list[MemoryItem]) -> dict:
    """Line the parties' statements up by topic and separate contested from common ground. Pure code."""
    topics: dict[str, dict] = {}
    for m in items:
        if m.metadata.get("nature") == "assertion" and m.metadata.get("party") and ":" in m.key:
            t = m.key.split(":")[1]
            if t in LABEL:
                topics.setdefault(t, {})[m.metadata["party"]] = {"value": m.content, "source": ref(m)}
    rows = []
    for t, by in topics.items():
        vals = {facts.norm(v["value"]) for v in by.values()}
        rows.append({"topic": t, "label": LABEL[t], "by_party": by, "status": "contested" if len(vals) > 1 else "agreed" if len(by) > 1 else "one side only"})
    rows.sort(key=lambda r: list(LABEL).index(r["topic"]))
    return {"rows": rows, "gaps": [{"gap": m.content, "source": ref(m)} for m in items if ":evidence_gap" in m.key]}


def sentence_ok(sentence: str, allowed_text: str) -> bool:
    if OVERSTATE.search(sentence):
        return False
    if not set(facts.dates(sentence)) <= set(facts.dates(allowed_text)):
        return False
    have = {n.replace(",", "") for n in re.findall(r"\d[\d,]*", allowed_text)}
    return all(n.replace(",", "") in have for n in re.findall(r"\d[\d,]*", sentence))


def summary_line(table: dict, claims: list[dict]) -> str:
    """The first thing a lawyer reads is built from checked records only."""
    split = [r["label"].lower() for r in table["rows"] if r["status"] == "contested"]
    a = f"The parties disagree on {' and '.join([', '.join(split[:-1]), split[-1]] if len(split) > 1 else split)}." if split else "The records show no direct disagreement between the parties."
    return a + (f" {len(claims)} research finding{'s' * (len(claims) != 1)} passed checking; read each with its source." if claims else "")


class Drafter:
    name = "drafter"

    def __init__(self, llm: LLMClient, prompts: dict | None = None):
        self.llm, self.prompts = llm, prompts or DEFAULTS

    async def brief(self, title: str, table: dict, research: dict | None, items: list[MemoryItem], open_actions: list[dict], notes: list[str], tier: Tier) -> dict:
        fl = [f"- {r['label']}: " + "; ".join(f"{p} says {v['value']}" for p, v in r["by_party"].items()) + f" ({r['status']})" for r in table["rows"]]
        cl = [f"- {c['text']}" for c in (research or {}).get("claims", [])]
        allowed = "\n".join(fl + cl)
        r = await self.llm.chat(self.prompts["drafter"], f"Matter: {title}\nFacts:\n" + "\n".join(fl) + ("\nChecked findings:\n" + "\n".join(cl) if cl else "") +
                                "\n\nWrite a 3-sentence overview: what is disputed, what the judgments suggest, what must still be obtained.", tier=tier, max_tokens=170, purpose="drafter",
                                offline=lambda: "The parties disagree on " + ", ".join(x["label"].lower() for x in table["rows"] if x["status"] == "contested") + ".")
        kept, dropped = [], []
        for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", " ".join(r.text.replace("**", "").split())):
            (kept if sentence_ok(s, allowed) else dropped).append(s)
        missing = [g["gap"] for g in table["gaps"]] + [f"Independent record that settles '{x['label'].lower()}' (the parties disagree)" for x in table["rows"] if x["status"] == "contested"]
        steps = [f"{m.content}" for m in items if m.key.startswith("commitment:")] + [f"[{a['status']}] {a['intent'].replace('_', ' ')}: {a['reason']}" for a in open_actions]
        return {"summary": summary_line(table, (research or {}).get("claims", [])), "overview": " ".join(kept), "overview_dropped": dropped, "accounts": table["rows"], "authorities": (research or {}).get("claims", []), "withheld_claims": (research or {}).get("withheld", []),
                "missing_evidence": missing, "next_steps": steps, "notes": notes, "stop_reason": (research or {}).get("stop_reason")}

    @staticmethod
    def render(b: dict) -> str:
        out = []
        out.append(b["summary"])
        n = 1
        out.append(f"{n}. Both accounts (party statements, not findings)")
        for r in b["accounts"]:
            out.append(f"   - {r['label']} [{r['status']}]: " + "; ".join(f"{p}: {v['value']} ({v['source']['document_id']} {v['source']['version']})" for p, v in r["by_party"].items()))
        n += 1
        out.append(f"{n}. Useful authorities")
        out += [f"   - [{c['status']}] {c['text']} " + "; ".join(f"({e['title'][:48]}, {e['citation']}, chars {e['start']}-{e['end']})" for e in c["evidence"]) for c in b["authorities"]] or ["   - No checked authority yet."]
        n += 1
        out.append(f"{n}. Missing evidence")
        out += [f"   - {x}" for x in b["missing_evidence"]] or ["   - None identified."]
        n += 1
        out.append(f"{n}. Next steps")
        out += [f"   - {x}" for x in b["next_steps"]] or ["   - No follow-up has been agreed yet."]
        if b["notes"]:
            n += 1
            out.append(f"{n}. Notes")
            out += [f"   - {x}" for x in b["notes"]]
        if b["overview"]:  # its dates and amounts are checked, its reasoning is not, so it never leads
            out.append(f"Model's overview, reasoning not checked: {b['overview']}")
        return "\n".join(out)


class Answerer:
    name = "answerer"

    def __init__(self, db: Database, memory: MemoryStore, llm: LLMClient, prompts: dict | None = None):
        self.db, self.memory, self.llm, self.prompts = db, memory, llm, prompts or DEFAULTS

    async def ask(self, pack: ContextPack, questions: list[str], tier: Tier) -> list[dict]:
        """Answer a batch in one call. An answer whose dates or numbers are not in the context becomes 'unknown'."""
        def offline():
            from ..investigation.index import stems
            lines, out = pack.text.splitlines()[1:], []
            for i, q in enumerate(questions):
                best = max(lines, key=lambda x: len(stems(q) & stems(x)), default="")
                ok = len(stems(q) & stems(best)) >= 2 and "UNCONFIRMED" not in best
                out.append({"q": i + 1, "a": best.lstrip("- ").split(" [")[0] if ok else "unknown"})
            return {"answers": out}
        r = await self.llm.chat(self.prompts["answerer"], f"Context:\n{pack.text}\n\nQuestions:\n" + "\n".join(f"{i + 1}. {q}" for i, q in enumerate(questions)), tier=tier,
                                max_tokens=60 * len(questions) + 40, schema=ANSWER_SCHEMA, purpose="answerer", offline=offline)
        got = {a["q"]: a["a"] for a in (r.data or {}).get("answers", [])}
        res = []
        for i, q in enumerate(questions):
            a = got.get(i + 1, "unknown")
            ok = a.strip().lower() == "unknown" or facts.grounded_value(a, pack.text)
            res.append({"question": q, "answer": a if ok else "unknown", "ungrounded": None if ok else a})
        return res

    def pack(self, gate: Gate, matter: str, query: str, budget: int, lessons: list[str] | None = None, history: list[str] | None = None) -> tuple[ContextPack, list[MemoryItem]]:
        ranked = recall(self.memory, gate, query, matter, k=200)  # the token budget decides what is left out, and reports it
        return build_context(gate.actor, matter, ranked, budget, lessons, history), [m for _, m in ranked]


class Coordinator:
    name = "coordinator"

    def __init__(self, db: Database):
        self.db = db

    def open_actions(self, gate: Gate, matter: str) -> list[dict]:
        w, a = gate.sql()
        return self.db.all(f"SELECT id,intent,status,reason,owner,due,priority,payload_json FROM actions WHERE {w % 'visibility'} AND matter_id=? AND status IN ('proposed','needs_clarification','approved') ORDER BY created_at", [*a, matter])

    def own_items(self, gate: Gate, items: list[MemoryItem]) -> list[dict]:
        """What this person owes, from records they are allowed to read."""
        me = gate.actor.actor_id
        return [{"item": m.content.split(": ", 1)[-1], "due": m.metadata.get("due"), "source": ref(m)} for m in items if m.metadata.get("owner") == me and m.metadata.get("status") == "agreed"]

    def status(self, gate: Gate, matter: str, intent_hint: str) -> dict:
        """Truth comes from the ledger, not from an earlier message."""
        w, a = gate.sql()
        rows = self.db.all(f"SELECT a.id,a.intent,a.status,a.payload_json,e.id eff,e.committed_at FROM actions a LEFT JOIN effects e ON e.action_id=a.id WHERE {w % 'a.visibility'} AND a.matter_id=? ORDER BY a.created_at DESC".replace("org=", "a.org=").replace("matter_id IN", "a.matter_id IN"), [*a, matter])
        words = set(re.findall(r"[a-z]{4,}", intent_hint.lower()))
        rel = [r for r in rows if set(r["intent"].replace(":", "_").split("_")) & words] or rows
        saved = [r for r in rel if r["eff"]]
        return {"saved": [{"action_id": r["id"], "intent": r["intent"], "committed_at": r["committed_at"], "payload": json.loads(r["payload_json"])} for r in saved],
                "not_saved": [{"action_id": r["id"], "intent": r["intent"], "status": r["status"]} for r in rel if not r["eff"] and r["status"] != "cancelled"],
                "effect_count": {r["id"]: self.db.one("SELECT COUNT(*) n FROM effects WHERE action_id=?", (r["id"],))["n"] for r in saved}}


def as_context(items: list[MemoryItem]) -> str:
    return "\n".join(render_fact(m) for m in items)
