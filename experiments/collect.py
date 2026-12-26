"""Join every experiment CSV and the official common-case records into results/results.csv."""
import csv
import json

from lib import COLS, OUT, ROOT

rows = [r for p in sorted(OUT.glob("*.csv")) for r in csv.DictReader(open(p, encoding="utf-8"))]
for p in sorted((ROOT / "results/common").glob("*_*_*.json")):
    system, kind, tag = p.stem.split("_", 2)
    for r in json.loads(p.read_text(encoding="utf-8")):
        u = r.get("result", {}).get("usage", {})
        rows.append({"experiment": f"common_{kind}_{tag}", "question": "Q9", "approach": system, "changed_component": "whole system", "case_id": r["case_id"], "trial": r["trial"], "model": u.get("model"), "budget": "limits in the case file, 180 s",
                     "metric": "official_check_passed", "value": float(r["passed"]), "numerator": int(r["passed"]), "denominator": 1, "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"), "model_calls": u.get("model_calls"),
                     "tool_calls": u.get("tool_calls"), "cache_hits": 0, "elapsed_seconds": r["wall_seconds"], "cost_usd": 0.0, "status": "error: " + r["error"][:80] if "error" in r else "measured", "trace_path": str(p.relative_to(ROOT))})
with open(ROOT / "results/results.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, COLS)
    w.writeheader()
    w.writerows(rows)
print(f"results.csv: {len(rows)} rows")
