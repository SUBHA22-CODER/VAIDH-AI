"""Reads matter documents into typed, sourced facts. Model proposes, code checks every value against its sentence."""
import re

from .. import facts
from ..db.database import Database
from ..llm.client import LLMClient
from ..memory.store import MemoryStore
from ..policy import Gate
from ..prompts import DEFAULTS
from ..schemas.core import Tier
from ..workspace import DocumentStore
from ..workflows.tools import Tracer

TOPICS = ["invoice_amount", "amount_received", "amount_unpaid", "payment_status", "payment_date", "payment_reference", "certificate_date", "certificate_voluntariness",
          "hearing", "evidence_gap", "client_update", "other"]
FACT_SCHEMA = {"type": "object", "properties": {"facts": {"type": "array", "maxItems": 10, "items": {"type": "object", "properties": {
    "s": {"type": "integer"}, "t": {"type": "string", "enum": TOPICS}, "v": {"type": "string", "maxLength": 80}}, "required": ["s", "t", "v"], "additionalProperties": False}}},
    "required": ["facts"], "additionalProperties": False}
COMMIT_SCHEMA = {"type": "object", "properties": {"items": {"type": "array", "maxItems": 8, "items": {"type": "object", "properties": {
    "s": {"type": "integer"}, "owner": {"type": ["string", "null"]}, "what": {"type": "string", "maxLength": 80}, "due": {"type": ["string", "null"]},
    "status": {"type": "string", "enum": ["agreed", "held", "open"]}}, "required": ["s", "owner", "what", "due", "status"], "additionalProperties": False}}},
    "required": ["items"], "additionalProperties": False}
OBJECTS = [("bank", "bank_material"), ("letter", "demand_letter"), ("certificate", "certificate_copy"), ("research note", "research_note"), ("judgment", "research_note"),
           ("comparison", "comparison_update"), ("table", "comparison_update"), ("hearing", "hearing")]
BOILER = re.compile(r"assessment|fictional|internal matter reference|private reference|purchase order.*concerning", re.I)


NOT = re.compile(r"\b(?:not|never|no longer|nobody|no one|none|neither|nor|without|cannot|den(?:y|ies|ied)|disput(?:es|ed)|cancel\w*|vacated|postponed|adjourned)\b|n't\b", re.I)


def reverses(value: str, sentence: str) -> bool:
    """The sentence denies something and the value taken from it does not say so."""
    return bool(NOT.search(sentence)) and not NOT.search(value)


def party_of(text: str) -> str | None:
    m = re.match(r"\s*([A-Z][A-Z &]+?)\s+-\s", text)
    return m.group(1).title() if m else None


def rule_facts(sents: list[tuple[int, int, str]], kind: str, year: int | None = None) -> list[dict]:
    """High-precision patterns. They work offline and fill gaps the model leaves. `year` completes dates such as "18 April"."""
    out = []
    for i, (_, _, s) in enumerate(sents):
        low = facts.norm(s)
        d, a = facts.dates(s, None if re.search(r"\b(?:19|20)\d{2}\b", s) else year), facts.amounts(s)
        no = bool(NOT.search(s))  # such a sentence may say the opposite of the pattern, so only the wording that allows for it is used

        def add(t, v):
            out.append({"s": i, "t": t, "v": str(v), "origin": "rule"})
        if "hearing" in low and d and no:
            add("evidence_gap", " ".join(s.split())[:160])  # cancelled, moved or denied: a person must read it
        elif "hearing" in low and d and "this replaces" not in low:
            add("hearing", d[0])
        elif kind.startswith("client") and d and not low.startswith("sent"):
            add("hearing" if any("hearing" in facts.norm(x[2]) for x in sents) else "client_update", d[0])
        if "invoice" in low and a and "received" not in low and not no:
            add("invoice_amount", f"INR {a[0]:,}")
        if "received only" in low and a and not no:
            add("amount_received", f"INR {a[0]:,}")
        if "unpaid" in low and a and not no:
            add("amount_unpaid", f"INR {a[0]:,}")
        if re.search(r"was paid on", low) and d and not no:
            add("payment_date", d[0])
        if m := re.search(r"payment reference as ([A-Z0-9-]+)", s):
            add("payment_reference", m.group(1))
        if "completed in full" in low or "fully settled" in low:
            add("payment_status", "denies the invoice was fully settled" if "denies" in low else "says payment was not completed in full" if no else "says payment was completed in full")
        if "no-dues certificate" in low and d:
            add("certificate_date", d[0])
            if "signed voluntarily" in low:
                add("certificate_voluntariness", "not signed voluntarily" if no else "signed voluntarily")
            elif "demanded" in low and "release" in low and not no:
                add("certificate_voluntariness", "demanded before release of the remaining payment")
        if re.search(r"contains no bank statement|does not state the date|still being checked|cannot confirm", low):
            add("evidence_gap", " ".join(s.split())[:160])
    return out


def rule_commitments(lines: list[dict], year: int | None = None) -> list[dict]:
    out = []
    for i, ln in enumerate(lines):
        for s in re.split(r"(?<=[.?!])\s+", ln["text"]):
            low, d = facts.norm(s), facts.dates(s, year)
            if re.search(r"\bhold\b|haven't authorised|not authorised", low):
                out.append({"s": i, "owner": None, "what": s[:80], "due": None, "status": "held"})
            elif re.search(r"\bwho has it\b|assign .* when we know", low):
                out.append({"s": i, "owner": None, "what": s[:80] if "assign" in low else ln["text"][:80], "due": None, "status": "open"})
            elif m := re.search(r"\bi'll (?!let you)|\bi will ", low):
                out.append({"s": i, "owner": ln["speaker"], "what": s[m.end():][:80], "due": d[0] if d else None, "status": "agreed"})
            elif low.startswith("please") and d and i + 1 < len(lines) and re.match(r"(yes|ok|sure|will do)", lines[i + 1]["text"].lower()):
                out.append({"s": i, "owner": lines[i + 1]["speaker"], "what": s[7:87], "due": d[0], "status": "agreed"})
    return out


def object_of(text: str) -> str:
    low = facts.norm(text)
    found = [(low.index(needle), name) for needle, name in OBJECTS if needle in low]  # the first thing named is the object
    if found:
        return min(found)[1]
    return "_".join(re.findall(r"[a-z]{4,}", low)[:2]) or "follow_up"


class MatterAnalyst:
    name = "matter_analyst"

    def __init__(self, db: Database, docs: DocumentStore, memory: MemoryStore, llm: LLMClient, tracer: Tracer, prompts: dict | None = None):
        self.db, self.docs, self.memory, self.llm, self.tracer = db, docs, memory, llm, tracer
        self.prompts = prompts or DEFAULTS

    async def process(self, gate: Gate, doc_id: str, version: str) -> dict:
        """Idempotent per document version: extract, check, write memory. Returns the changes."""
        d = self.docs.read(gate, doc_id, version)
        if d is None:
            return {"doc": f"{doc_id}:{version}", "status": "not_available", "changes": []}
        done_key = f"processed:{doc_id}:{version}"
        if self.db.get_state(done_key):
            return {"doc": f"{doc_id}:{version}", "status": "already_processed", "changes": []}
        text = facts.unicodedata.normalize("NFKC", d["text"])
        stale = self.memory.invalidate_source(doc_id, d["supersedes"]) if d["supersedes"] else []
        changes = await (self._transcript if d["kind"] == "transcript" else self._facts)(gate, d, text)
        self.db.set_state(done_key, True)
        res = {"doc": f"{doc_id}:{version}", "kind": d["kind"], "status": "processed", "stale_keys": stale, "changes": changes}
        self.tracer.event(self.name, "process_document", {"doc": res["doc"]}, res)
        return res

    async def _facts(self, gate: Gate, d: dict, text: str) -> list[dict]:
        sents = [s for s in facts.split_sentences(text) if not BOILER.search(s[2])]
        numbered = "\n".join(f"{i}. {' '.join(s[2].split())}" for i, s in enumerate(sents))
        rules = rule_facts(sents, d["kind"], int(facts.dates(text)[0][:4]) if facts.dates(text) else None)
        got: list[dict] = []
        # Short notices and messages whose key fact the rules already read do not need a model call.
        if not (rules and len(text) < 700):
            r = await self.llm.chat(self.prompts["fact_extractor"], f"Topics: {', '.join(TOPICS)}\nDocument kind: {d['kind']}\n{numbered}", tier=Tier.FAST, max_tokens=330,
                                schema=FACT_SCHEMA, purpose="fact_extractor", offline={"facts": []})
            got = [f | {"origin": "model"} for f in (r.data or {}).get("facts", [])]
        year = int((facts.dates(text) or [str(d["delivered_at"] or "")])[0][:4] or 0) or None  # a date without a year takes it from the document, then from its arrival
        party, changes, seen, rejected = party_of(text), [], set(), 0
        nature = "court" if d["authority"] >= facts.COURT_LEVEL else "assertion"
        for f in rules + got:  # rules first: they are exact; the model adds what the rules do not cover
            if not 0 <= f["s"] < len(sents) or f["t"] in ("other", "client_update") and f["origin"] == "model":
                rejected += 1
                continue
            sent = sents[f["s"]][2]
            topic, val = f["t"], f["v"].strip()
            if topic in ("hearing", "payment_date", "certificate_date"):
                dd = facts.dates(val, year)
                if not dd or dd[0] not in facts.dates(sent, year) or f["origin"] == "model" and NOT.search(sent):
                    rejected += 1
                    continue
                val = dd[0]
                needle = {"hearing": "hearing", "certificate_date": "certificate", "payment_date": "paid"}[topic]
                if f["origin"] == "model" and needle not in facts.norm(sent):
                    rejected += 1
                    continue
            elif f["origin"] == "model" and (not facts.grounded_value(val, sent) or topic != "evidence_gap" and reverses(val, sent)):
                rejected += 1
                continue
            key = "hearing" if topic == "hearing" else f"{(party or d['kind']).lower().split()[0]}:{topic}" + (f":{f['s']}" if topic == "evidence_gap" else "")
            if key in seen:
                continue
            seen.add(key)
            meta = {"nature": nature, "party": party, "quote": sent, "start": sents[f["s"]][0], "end": sents[f["s"]][1], "origin": f["origin"]}
            if topic == "hearing":
                meta |= {"time": facts.time_of_day(sent), "location": (m.group(0) if (m := re.search(r"Room \w+", sent)) else None)}
            w = self.memory.write(gate, d["matter_id"], key, val, source_doc_id=d["doc_id"], source_version=d["version"], authority=d["authority"], scope=d["visibility"],
                                  confidence=0.95 if nature == "court" else 0.7, tentative=topic == "hearing" and (d["authority"] < facts.COURT_LEVEL or bool(facts.TENTATIVE.search(sent))),
                                  metadata=meta, at=d["delivered_at"])
            changes.append(w | {"value": val})
        self.tracer.event(self.name, "check_extraction", {"doc": d["doc_id"], "rules": len(rules), "model": len(got)}, {"written": len(changes), "rejected_ungrounded": rejected})
        return changes

    async def _transcript(self, gate: Gate, d: dict, text: str) -> list[dict]:
        lines = [{"speaker": m.group(2).lower(), "text": " ".join(m.group(3).split()), "start": m.start(), "end": m.end()}
                 for m in re.finditer(r"(?ms)^(\[\w+\]\s*)?([A-Z][a-z]+):\s(.+?)(?=\n\s*\n|\n\[|\Z)", text)]
        if not lines:
            return []
        year = int((facts.dates(text) or ["2026"])[0][:4])
        r = await self.llm.chat(self.prompts["commitments"], "\n".join(f"{i}. {x['speaker']}: {x['text']}" for i, x in enumerate(lines)), tier=Tier.REASONING, max_tokens=420,
                                schema=COMMIT_SCHEMA, purpose="commitments", offline=lambda: {"items": rule_commitments(lines, year)})
        speakers = {x["speaker"] for x in lines}
        merged: dict[str, dict] = {}
        for origin, items in (("model", (r.data or {}).get("items", [])), ("rule", rule_commitments(lines, year))):
            for it in items:
                if not 0 <= it["s"] < len(lines):
                    continue
                near = " ".join(x["text"] for x in lines[max(0, it["s"] - 2): it["s"] + 3])
                owner = (it["owner"] or "").lower().strip() or None
                due = (facts.dates(it["due"], year) or [None])[0] if it["due"] else None
                if owner and owner not in speakers or due and due not in facts.dates(near, year):
                    continue  # invented owner or date
                obj = object_of(it["what"])
                if origin == "rule" and it["status"] == "held" and obj not in {n for _, n in OBJECTS}:
                    continue  # "we haven't authorised dispatch" qualifies the line before it
                cur = merged.get(obj)
                if cur is None:
                    merged[obj] = it | {"owner": owner, "due": due, "origin": origin}
                elif origin == "rule":  # exact speech patterns settle speaker, hold/open status and missing dates
                    if it["status"] in ("held", "open"):
                        cur |= {"s": it["s"], "status": it["status"], "owner": None, "due": None, "origin": "both"}
                    elif due or cur["due"] is None:
                        cur |= {"s": it["s"], "due": due or cur["due"], "owner": owner, "status": "agreed", "origin": "both"}
        changes = []
        for obj, it in merged.items():
            ln = lines[it["s"]]
            val = f"{(it['owner'] or 'no owner').capitalize()}: {it['what'].strip().rstrip('.,;: ')}" + (f", due {it['due']}" if it["due"] else ", no date agreed") + f" ({it['status']})"
            w = self.memory.write(gate, d["matter_id"], f"commitment:{obj}", val, source_doc_id=d["doc_id"], source_version=d["version"], authority=d["authority"], scope=d["visibility"],
                                  confidence=0.8, metadata={"nature": "commitment", "owner": it["owner"], "due": it["due"], "status": it["status"], "object": obj, "quote": ln["text"],
                                                            "start": ln["start"], "end": ln["end"], "origin": it["origin"]}, at=d["delivered_at"])
            changes.append(w | {"value": val, "status": it["status"]})
        return changes
