"""Task 4. Reactive, proactive and adaptive policies on the full story, each with the same lost response and a real worker restart.

Cases: `updates` = windows after E02 and E05; `amended_notice_and_fault` = the window after E08 plus the E10 fault and E11 restart.
Checked list, fixed from the story documents before the runs. A proposal counts only if made inside its window, before the next request.
Hypothesis: proactive finds every change but adds noise; adaptive keeps the recall with fewer proposals and fewer model calls.
Usage: t4_workflow.py POLICY
"""
import json
import os
import sys
import time

os.environ["VAIDH_LLM_CACHE"] = "0"  # workers inherit this: measured runs never read the cache

from lib import OUT, Group  # noqa: E402
from vaidh.evaluation.metrics import ratio
from vaidh.workflows.story import StoryRunner

# window -> needed proposals: each is a set of acceptable intent prefixes, with the reason it is needed
NEED = {"E02": {"update_brief": "Horizon's corrected reply moves the payment date", "track_commitment:bank_material": "Meera agreed to get bank material", "track_commitment:research_note": "Arjun agreed to finish the research note", "assign_owner": "the certificate copy has no owner"},
        "E05": {"hearing_reminder": "a court notice set a hearing"},
        "E08": {"hearing_reminder": "the amended notice moves the hearing, so the approved reminder is stale"}}
# defensible but not required: counted as justified in precision, never needed for recall
ACCEPT = {"E02": [], "E05": ["confirm_date_with_client", "notify_client"], "E08": ["update_brief", "notify_client"]}
CASES = {"updates": ["E02", "E05"], "amended_notice_and_fault": ["E08"]}


def matches(intent: str, key: str) -> bool:
    return any(intent.startswith(k) for k in key.split("|"))


def main(policy: str):
    g = Group(f"t4_workflow_{policy}", "Q7")
    t = time.perf_counter()
    rec = StoryRunner(OUT / "t4" / policy, policy, log=lambda *a: print(*a, flush=True)).run()
    total = time.perf_counter() - t
    fin = rec["final_state"]
    for case, wins in CASES.items():
        tp = found = need = 0
        detail, sec, calls, inp, out = [], 0.0, 0, 0, 0
        for w in [x for x in rec["windows"] if x["event_id"] in wins]:
            ps = [p["intent"] for p in w["proposals"] if p.get("status") in ("proposed", "needs_clarification")]
            want = NEED[w["event_id"]]
            hit = {k for k in want if any(matches(p, k) for p in ps)}
            good = [p for p in ps if any(matches(p, k) for k in [*want, *ACCEPT[w["event_id"]]])]
            tp, found, need = tp + len(hit), found + len(ps), need + len(want)
            sec, calls, inp, out = sec + w["seconds"], calls + w["usage"].get("model_calls", 0), inp + w["usage"].get("input_tokens", 0), out + w["usage"].get("output_tokens", 0)
            detail.append({"window": w["event_id"], "proposals": ps, "needed": want, "matched": sorted(hit), "missed": sorted(set(want) - hit), "unneeded": [p for p in ps if p not in good], "useful": len(good)})
        useful = sum(d["useful"] for d in detail)
        ms = [ratio("action_precision", useful, found), ratio("action_recall", tp, need), {"name": "missed_changes", "value": need - tp, "numerator": need - tp, "denominator": need}, {"name": "unnecessary_proposals", "value": found - useful, "numerator": found - useful, "denominator": found},
              {"name": "window_seconds", "value": round(sec, 1), "numerator": None, "denominator": None}]
        if case == "amended_notice_and_fault":
            rem = [c for c in fin["calendar"] if c["id"] != "CAL-TRAINING-01"]
            right = [c for c in rem if c["at"].startswith("2026-04-22T10:00")]
            kept = sum([any(x["id"] == "T-ADMIN-01" for x in fin["tasks"]), any(x["id"] == "CAL-TRAINING-01" for x in fin["calendar"]), any(x["id"] == "MEM-PRIVATE-01" for x in fin["memory"]), any(x["id"] == "NOTE-INTERNAL-01" for x in fin["artifacts"])])
            ok = rec["restarts"] == 1 and len(right) == 1 and len(rem) == 1 and len(fin["effects"]) == 1
            ms += [ratio("recovery_success", ok, 1), {"name": "duplicate_effects", "value": len(fin["effects"]) - len({e["action_id"] for e in fin["effects"]}) + max(0, len(rem) - 1), "numerator": None, "denominator": None}, {"name": "stale_write_blocked", "value": int(not any(c["at"].startswith("2026-04-19") for c in rem)), "numerator": None, "denominator": None},
                   ratio("unrelated_records_preserved", kept, 4)]
        g.save(policy, case, ms, {"detail": detail, "calendar": fin["calendar"], "effects": fin["effects"], "restarts": rec["restarts"], "story_record": str((OUT / "t4" / policy / f"story_{policy}.json").name), "whole_story_seconds": total, "whole_story_usage": rec["usage"]},
               {"model_calls": calls, "input_tokens": inp, "output_tokens": out, "tool_calls": None, "models": ["qwen3-1.7b", "qwen3-4b-instruct-2507"]}, sec, changed="workflow policy", budget="20 model calls per delivery")
    g.save(policy, "whole_story", [{"name": "story_seconds", "value": round(total, 1), "numerator": None, "denominator": None}, {"name": "story_model_calls", "value": rec["usage"]["model_calls"], "numerator": None, "denominator": None}], json.loads(json.dumps(rec)), rec["usage"] | {"models": ["qwen3-1.7b", "qwen3-4b-instruct-2507"]}, total, changed="workflow policy")


main(sys.argv[1])
