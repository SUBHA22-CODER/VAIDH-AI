"""Baseline: one model, one loop, every tool. Same tools, permissions, model and limits as the full system."""
import json

from ..llm.models import estimate_tokens
from ..schemas.core import Complexity, ExecutionMode, Route, Tier
from ..workflows.tools import ToolError

STEP_SCHEMA = {"type": "object", "properties": {"tool": {"type": "string"}, "args": {"type": "object"}}, "required": ["tool", "args"]}


def signature(name: str, args_model) -> str:
    """Name every argument, its allowed values and whether it may be left out."""
    s = args_model.model_json_schema()
    parts = []
    for k, p in s.get("properties", {}).items():
        allowed = next((o["enum"] for o in [p, *p.get("anyOf", [])] if "enum" in o), None)
        parts.append(k + (f"={'|'.join(allowed)}" if allowed else "") + ("" if k in s.get("required", []) else " (optional)"))
    return f"{name}({', '.join(parts)})"


async def run_single(run, max_steps: int | None = None) -> tuple[str, Route]:
    skip = {"execute_action"}
    names = [n for n in run.tools.available() if n not in skip]
    desc = "\n".join(f"- {signature(n, run.tools.tools[n].args_model)}: {run.tools.tools[n].description}" for n in names)
    system = run.prompts["single_agent"] + f"\nTools:\n{desc}\n- finish(answer): final answer, with document ids for every claim"
    hist, answer = [], ""
    max_steps = max_steps or run.llm.max_calls or 20  # the same model-call limit as the other approaches
    for i in range(max_steps):
        last = i == max_steps - 1 or (run.llm.max_calls is not None and run.llm.usage.model_calls >= run.llm.max_calls - 1)
        user = f"Request: {run.text}\n" + ("\n".join(hist) if hist else "No tool used yet.") + ("\nYou must finish now." if last else "\nNext step?")
        while estimate_tokens(user) > 2600 and len(hist) > 1:
            hist.pop(0)
            user = f"Request: {run.text}\n" + "\n".join(hist) + "\nNext step?"
        r = await run.llm.chat(system, user, tier=Tier.REASONING, max_tokens=900, schema=STEP_SCHEMA, purpose="single_agent", offline={"tool": "finish", "args": {"answer": "No model available."}})
        if r.degraded and not last and run.llm.s.llm_provider != "mock":
            continue  # a failed call is not an answer
        if r.degraded and run.llm.s.llm_provider != "mock":
            break  # the last step gave nothing usable: this is a failed run, not an answer
        d = r.data or {}
        if d.get("tool") == "finish" or last:
            a = d.get("args", {})
            answer = a.get("answer") if isinstance(a.get("answer"), str) else json.dumps(a, ensure_ascii=False)
            break
        try:
            out = await run.tools.call(d.get("tool", ""), "single_agent", **(d.get("args") or {}))
            hist.append(f"Step {i + 1}: {d['tool']}({json.dumps(d['args'])}) -> {json.dumps(out, ensure_ascii=False, default=str)[:1500]}")
        except (ToolError, TypeError) as e:
            hist.append(f"Step {i + 1}: {d.get('tool')} failed: {e}")
    if not answer or answer == "{}":
        run.status = "failed"
    return answer or "", Route(complexity=Complexity.SIMPLE, intent="single_agent", mode=ExecutionMode.SINGLE_AGENT, tier=Tier.REASONING, tools=names)
