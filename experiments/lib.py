"""Shared experiment helpers: one JSON per run, one row per metric, every attempt kept."""
import csv
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from vaidh.config import get_settings  # noqa: E402
from vaidh.db.database import Database  # noqa: E402
from vaidh.llm.client import LLMClient  # noqa: E402
from vaidh.orchestrator.engine import Vaidh  # noqa: E402
from vaidh.workflows import story  # noqa: E402

OUT = ROOT / "results/experiments"
COLS = ["experiment", "question", "approach", "changed_component", "case_id", "trial", "model", "budget", "metric", "value", "numerator", "denominator", "input_tokens", "output_tokens", "model_calls", "tool_calls", "cache_hits",
        "elapsed_seconds", "cost_usd", "status", "trace_path"]
HOLD = "api spend 0 (local CPU); compute reported as seconds"
S = get_settings()
MOCK = S.llm_provider == "mock"
if not MOCK:
    os.environ["VAIDH_LLM_STRICT"] = "1"  # inherited by the worker processes
    S.llm_strict = True  # an outage stops the experiment; it is never filled in by rules or by the other model


def preflight() -> None:
    """Both models must return valid structured output before anything is measured."""
    import asyncio

    from vaidh.schemas.core import Tier
    schema = {"type": "object", "properties": {"verdict": {"type": "string", "enum": ["yes", "no"]}}, "required": ["verdict"], "additionalProperties": False}
    for tier in (Tier.FAST, Tier.REASONING):
        r = asyncio.run(LLMClient(S, use_cache=False).chat("Answer the question.", "Is water wet?", tier=tier, max_tokens=30, schema=schema))
        want = S.fast_model if tier == Tier.FAST else S.reasoning_model
        if r.degraded or r.model != want or (r.data or {}).get("verdict") not in ("yes", "no"):
            raise SystemExit(f"preflight failed for {want}: {r.error or r.text}")


if not MOCK:
    preflight()
FX = story.load_fixture(S.data / "story")
PEOPLE = {c["actor_id"]: story.make_actor(c) for c in FX["characters"]}


def fresh(name: str, upto: str | None = None) -> Vaidh:
    """A clean workspace for each run; the read-only library is shared."""
    p = OUT / "state" / f"{name}.sqlite"
    p.parent.mkdir(parents=True, exist_ok=True)
    for f in p.parent.glob(p.name + "*"):
        f.unlink()
    db = Database(p)
    story.seed_workspace(db, FX)
    return Vaidh(S, db=db)


def llm(n: int | None = None, **kw) -> LLMClient:
    return LLMClient(S, max_calls=n, use_cache=False, **kw)  # measured runs never read the cache


class Group:
    def __init__(self, name: str, question: str):
        self.name, self.question, self.rows, self.t0 = name, question, [], time.time()

    def save(self, approach: str, case: str, metrics: list, raw: dict, usage: dict, seconds: float, *, changed: str, budget: str = "20 model calls", trial: int = 1, model: str | None = None, status: str = "measured") -> None:
        if status == "measured" and MOCK:
            status = "offline rules, not a model result"
        elif status == "measured" and usage.get("degraded_calls"):
            status = f"partly degraded: {usage['degraded_calls']} call(s) gave no usable output"
        d = OUT / self.name
        d.mkdir(parents=True, exist_ok=True)
        path = d / f"{case}__{approach}__t{trial}.json"
        path.write_text(json.dumps(raw, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
        for m in metrics:
            m = m if isinstance(m, dict) else m.model_dump()
            self.rows.append({"experiment": self.name, "question": self.question, "approach": approach, "changed_component": changed, "case_id": case, "trial": trial, "model": model or "+".join(usage.get("models", [])), "budget": budget,
                              "metric": m["name"], "value": "n/a" if m["value"] is None else m["value"], "numerator": m.get("numerator"), "denominator": m.get("denominator"), "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
                              "model_calls": usage.get("model_calls"), "tool_calls": usage.get("tool_calls"), "cache_hits": usage.get("cache_hits", 0), "elapsed_seconds": round(seconds, 2), "cost_usd": 0.0, "status": status, "trace_path": str(path.relative_to(ROOT))})
        print(f"[{time.time() - self.t0:6.0f}s] {self.name} {case} {approach}: " + ", ".join(f"{(m if isinstance(m, dict) else m.model_dump())['name']}={(m if isinstance(m, dict) else m.model_dump())['value']}" for m in metrics) + f" | calls {usage.get('model_calls')} degraded {usage.get('degraded_calls', 0)} models {usage.get('models')} {seconds:.0f}s", flush=True)
        self.write()

    def write(self) -> None:
        with open(OUT / f"{self.name}.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, COLS)
            w.writeheader()
            w.writerows(self.rows)


def collect() -> None:
    rows = [r for p in sorted(OUT.glob("*.csv")) for r in csv.DictReader(open(p, encoding="utf-8"))]
    with open(ROOT / "results/results.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, COLS)
        w.writeheader()
        w.writerows(rows)
    print(f"results.csv: {len(rows)} rows")
