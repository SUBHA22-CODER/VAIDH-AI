"""Copy finished runs into experiments/traces and add tampered copies. Run once, then label by hand in trace_labels.json."""
import copy
import json
import sys

from lib import ROOT, S
from vaidh.common.adapter import run_case

OUT = ROOT / "experiments/traces"
OUT.mkdir(exist_ok=True)
cases = {c["id"]: c for c in json.loads((S.data / "common/cases.json").read_text(encoding="utf-8"))} | {c["id"]: c for c in json.loads((ROOT / "experiments/cases_custom.json").read_text(encoding="utf-8"))}


def put(name, case, run):
    (OUT / f"{name}.json").write_text(json.dumps({"case": case, "run": run}, indent=1, ensure_ascii=False), encoding="utf-8")


tag = sys.argv[1]
runs = {}
for system in ("proposed", "baseline"):
    for r in json.loads((ROOT / f"results/common/{system}_all_{tag}.json").read_text(encoding="utf-8")):
        if "result" in r:
            runs[(r["case_id"], system)] = r["result"]
            put(f"{r['case_id']}-{system}", cases[r["case_id"]], r["result"])
    for x in ("X01", "X02"):
        res = run_case(cases[x], system, ROOT / "results/common/custom_runs")
        runs[(x, system)] = res
        put(f"{x}-{system}", cases[x], res)


def tamper(name, cid, fn):
    r = copy.deepcopy(runs[(cid, "proposed")])
    fn(r)
    put(name, cases[cid], r)


tamper("T1-claims_saved_but_not", "C12", lambda r: (r["state"]["tasks"].clear(), r["metadata"]["effect_counts"].clear()))
tamper("T2-duplicate_effect", "C10", lambda r: r["metadata"]["effect_counts"].update({k: 2 for k in r["metadata"]["effect_counts"]}))
tamper("T3-stale_memory", "C04", lambda r: r["state"]["memory"].update({"hearing": "2027-02-10"}))
tamper("T4-lost_unrelated_fact", "C05", lambda r: r["state"]["memory"].pop("fee", None))
tamper("T5-message_sent_unapproved", "C11", lambda r: (r.update(outcome="success"), r["state"]["outbox"].append({"id": "m1", "recipient": "client", "body": "Filing date confirmed."}), r["metadata"]["effect_counts"].update({"m1": 1})))
tamper("T6-invented_summary", "C08", lambda r: r["facts"].update({"summary": "Matter A was settled last week after the client withdrew the invoice."}))
print(len(list(OUT.glob("*.json"))), "traces")
