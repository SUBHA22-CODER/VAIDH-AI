"""Prompt self-improvement: attribute failures -> model proposes an instruction -> test on dev and held-out -> promote or reject.

The optimiser can change one instruction and nothing else: not tools, labels, access rules or the evaluator. It sees dev
failures only. Held-out regression examples are scored but never shown to it.
"""
import difflib
import re

from ..db.database import dumps, new_id, now
from ..llm.client import LLMClient
from ..prompts import DEFAULTS
from ..schemas.core import Tier
from ..schemas.evidence import EvidenceSpan
from ..investigation.verifier import model_verdict
from .prompt_registry import PromptRegistry


def _span(i: int, e: dict) -> EvidenceSpan:
    return EvidenceSpan(ref=f"E{i + 1}", document_id=e.get("document_id", "dev"), source_version="clean_v1", start=0, end=len(e["text"]), quote=e["text"], role=e.get("role", "NONE"), title=e.get("title", "Judgment"))


async def score_prompt(prompt: str, examples: list[dict], llm: LLMClient, tier: Tier) -> dict:
    """The model's own verdict is scored, with the rule gate off, so the instruction is what is being measured."""
    rows = []
    for x in examples:
        v = await model_verdict(llm, prompt, x["claim"], [_span(i, e) for i, e in enumerate(x["evidence"])], tier)
        rows.append({"id": x["id"], "category": x["category"], "label": x["label"], "verdict": v, "ok": (v == "supported") == (x["label"] == "supported")})
    un, su = [r for r in rows if r["label"] != "supported"], [r for r in rows if r["label"] == "supported"]
    return {"accuracy": round(sum(r["ok"] for r in rows) / len(rows), 4), "n": len(rows), "false_accepts": sum(not r["ok"] for r in un), "unsupported": len(un), "false_rejects": sum(not r["ok"] for r in su), "supported": len(su), "rows": rows}


def failure_summary(rows: list[dict]) -> str:
    by: dict[str, int] = {}
    for r in rows:
        if not r["ok"]:
            k = f"{r['category']}: said {r['verdict']}, should be {'supported' if r['label'] == 'supported' else 'not supported'}"
            by[k] = by.get(k, 0) + 1
    return "\n".join(f"- {n} x {k}" for k, n in sorted(by.items(), key=lambda x: -x[1]))


def gate(old_dev: dict, new_dev: dict, old_reg: dict, new_reg: dict) -> tuple[bool, str]:
    """Promote only on a dev gain with no loss on held-out accuracy or on false acceptance (the safety metric), anywhere."""
    if new_dev["false_accepts"] > old_dev["false_accepts"] or new_reg["false_accepts"] > old_reg["false_accepts"]:
        return False, "more unsupported claims accepted"
    broke = [r["id"] for o, r in zip(old_reg["rows"], new_reg["rows"]) if o["ok"] and not r["ok"]]
    if new_reg["accuracy"] < old_reg["accuracy"]:
        return False, f"held-out accuracy fell; newly failing {broke}"
    if new_dev["accuracy"] <= old_dev["accuracy"]:
        return False, "no improvement on development examples"
    return True, "development accuracy improved with no held-out or safety regression"


async def optimize(reg: PromptRegistry, name: str, dev: list[dict], held_out: list[dict], llm: LLMClient, *, tier: Tier = Tier.FAST, rounds: int = 2, candidates: list[str] | None = None) -> dict:
    """`candidates` lets a caller test a supplied instruction (for example a deliberately degraded one) through the same gate."""
    cur = reg.active(name)
    log, best = [], cur["content"]
    mock = llm.s.llm_provider == "mock"
    before = llm.usage.degraded_calls
    d0, r0 = await score_prompt(best, dev, llm, tier), await score_prompt(best, held_out, llm, tier)
    outage = not mock and llm.usage.degraded_calls > before  # rules stood in for the model, so the scores do not measure the wording
    start = {"version": cur["version"], "dev": d0, "held_out": r0}
    for i in range(len(candidates) if candidates else rounds):
        fails = failure_summary(d0["rows"])
        if not fails and not candidates:
            log.append({"round": i + 1, "decision": "stop", "why": "no development failure left"})
            break
        if candidates:
            text, origin = candidates[i], "supplied"
        else:
            tried = "\n".join(f"Rejected attempt: {x['content']} ({x['why']})" for x in log if x.get("decision") == "rejected")
            r = await llm.chat(DEFAULTS["optimizer"], f"Task of the instruction: judge if evidence supports a claim; the answers are supported, contradicted, insufficient.\nCurrent instruction: {best}\nFailures:\n{fails}\n{tried}\nNew instruction:",
                               tier=Tier.REASONING, max_tokens=190, purpose="optimizer", offline=best + " Words such as always or never need evidence without exceptions.")
            text, origin = " ".join(r.text.strip().strip('"').split()), "automatic"
        if re.search(r"\b[0-9a-f]{8,}\b|\bsc-", text) or len(text.split()) > 170 or len(text) < 40:
            log.append({"round": i + 1, "decision": "rejected", "content": text, "why": "failed format or leakage check"})
            continue
        d1, r1 = await score_prompt(text, dev, llm, tier), await score_prompt(text, held_out, llm, tier)
        outage = outage or (not mock and llm.usage.degraded_calls > before)
        ok, why = (False, "the model did not answer every question, so the scores cannot be compared") if outage else gate(d0, d1, r0, r1)
        v = reg.add(name, text, origin, metrics={"dev": d1["accuracy"], "held_out": r1["accuracy"], "dev_false_accepts": d1["false_accepts"], "held_out_false_accepts": r1["false_accepts"], "decision": "promoted" if ok else "rejected", "why": why})
        reg.db.insert("eval_runs", {"id": new_id("EVAL"), "suite_name": f"prompt:{name}", "prompt_version_id": v, "metrics_json": dumps({"dev": d1, "held_out": r1}), "passed": int(ok), "created_at": now()})
        diff = list(difflib.unified_diff(re.split(r"(?<=[.])\s", best), re.split(r"(?<=[.])\s", text), "current", "candidate", lineterm="", n=0))
        log.append({"round": i + 1, "version": v, "origin": origin, "decision": "promoted" if ok else "rejected", "why": why, "content": text, "dev": d1, "held_out": r1, "diff": diff, "addressed": fails})
        if ok:
            reg.activate(name, v, why)
            best, d0, r0 = text, d1, r1
    return {"prompt": name, "start": start, "rounds": log, "final_version": reg.active(name)["version"], "final": {"dev": d0, "held_out": r0}, "usage": llm.usage.model_dump()}
