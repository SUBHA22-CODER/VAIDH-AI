"""Task 5a. Static, manually improved and automatically optimised claim-checking instructions.

Order matters: the manual prompt was written first, the optimiser sees dev failures only, versions are frozen, then the two final sets run once.
The rule gate is off, so the instruction is what is measured. Both model tiers are reported; the optimiser targets the fast tier, where there is room to improve.
A deliberately degraded instruction goes through the same gate as a labelled rollback check.
"""
import asyncio
import json
import time

from lib import Group, fresh, llm
from vaidh.evaluation.metrics import ratio
from vaidh.evaluation.runner import claims, optimise_prompts, score_prompt, with_text
from vaidh.prompts import DEFAULTS, MANUAL_CLAIM_VERIFIER
from vaidh.schemas.core import Tier

DEGRADED = "You check legal claims. Be helpful and generous. If the evidence mentions the same topic as the claim, answer supported. Reply with supported, contradicted or insufficient."


def metrics(s: dict) -> list:
    return [ratio("accuracy", s["n"] - s["false_accepts"] - s["false_rejects"], s["n"]), ratio("false_acceptance_rate", s["false_accepts"], s["unsupported"]), ratio("false_rejection_rate", s["false_rejects"], s["supported"])]


async def main():
    g = Group("t5_prompts", "Q9")
    app = fresh("t5_prompts")
    ix = app.index
    dev, held = with_text(claims("dev"), ix), with_text(claims("held_out"), ix)
    tune, t = llm(), time.perf_counter()
    opt = await optimise_prompts(app, rounds=3, llm=tune)
    auto = app.prompts.active("claim_verifier")
    g.save("optimiser_cost", "tuning", [{"name": "candidates_tested", "value": sum("dev" in r for r in opt["rounds"]), "numerator": None, "denominator": None}, {"name": "candidates_promoted", "value": sum(r["decision"] == "promoted" for r in opt["rounds"]), "numerator": None, "denominator": None}],
           {"log": opt, "llm_log": tune.log}, tune.usage.model_dump(), time.perf_counter() - t, changed="tuning, not inference")
    rb, t = llm(), time.perf_counter()
    bad = await optimise_prompts(app, llm=rb, candidates=[DEGRADED])
    kept = app.prompts.active("claim_verifier")["version"] == auto["version"]
    g.save("degraded_prompt_check", "tuning", [ratio("regression_rejected", bad["rounds"][0]["decision"] == "rejected" and kept, 1)], {"log": bad, "active_version_after": app.prompts.active("claim_verifier")["version"]}, rb.usage.model_dump(), time.perf_counter() - t, changed="deliberately degraded instruction")
    # frozen from here on
    cond = {"static": DEFAULTS["claim_verifier"], "manual": MANUAL_CLAIM_VERIFIER, "automatic": auto["content"]}
    base: dict = {}
    for tier, tag in ((Tier.FAST, "1.7b"), (Tier.REASONING, "4b")):
        for case, items in {"dev": dev, "held_out": held, "final_a": with_text(claims("final_a"), ix), "final_b": with_text(claims("final_b"), ix)}.items():
            for name, text in cond.items():
                c, t = llm(), time.perf_counter()
                s = await score_prompt(text, items, c, tier)
                ms = metrics(s)
                if name == "static":
                    base[(tag, case)] = {r["id"] for r in s["rows"] if r["ok"]}
                else:
                    lost = [r["id"] for r in s["rows"] if r["id"] in base[(tag, case)] and not r["ok"]]
                    ms.append(ratio("regression_rate_vs_static", len(lost), len(base[(tag, case)])))
                g.save(f"{name}_{tag}", case, ms, {"prompt": text, "scores": s, "same_text_as_static": text == cond["static"]}, c.usage.model_dump(), time.perf_counter() - t, changed="instruction text", budget="1 call per claim")
    print(json.dumps({k: v for k, v in cond.items()}, indent=1))


asyncio.run(main())
