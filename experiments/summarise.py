"""Build results/tables.md from results/results.csv, so that no number in a report is typed by hand.

Rows from offline rules are counted and left out of the averages. Rows where the model answered but its output could not
be used stay in: strict mode already stops an experiment when a model server fails, so such a row is a real failure.
The common cases have their own report, results/common/summary_equal.md and summary_names.md, which keep timeouts apart from wrong answers.
"""
from pathlib import Path
import csv
from collections import defaultdict

ROOT = Path(__file__).resolve().parents[1]  # not from lib, which needs the models


def num(x: str) -> float | None:
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def show(rs: list[dict]) -> str:
    v = [x for r in rs if (x := num(r["value"])) is not None]
    if not v:
        return ""
    n, d = [num(r["numerator"]) for r in rs], [num(r["denominator"]) for r in rs]
    if None not in n + d and sum(d):  # a proportion: pool the counts and show them
        return f"{sum(n) / sum(d):.2f} ({sum(n):g}/{sum(d):g})"
    return f"{sum(v) / len(v):.3g}"


def main() -> None:
    rows = list(csv.DictReader(open(ROOT / "results/results.csv", encoding="utf-8")))
    by = defaultdict(list)
    for r in rows:
        if r["experiment"].startswith("common_"):
            continue
        by[r["experiment"]].append(r)
    out = ["# Experiment tables", "", "Made by `experiments/summarise.py`. Proportions pool the counts of all cases and show them in brackets. Other values are means over cases."]
    for exp, rs in by.items():
        used = lambda r: r["status"].startswith(("measured", "partly degraded"))
        bad, poor = [r for r in rs if not used(r)], len({(r["approach"], r["case_id"]) for r in rs if r["status"].startswith("partly")})
        rs = [r for r in rs if used(r)]
        metrics = list(dict.fromkeys(r["metric"] for r in rs))
        out += ["", f"## {exp}", "", f"Cases: {', '.join(sorted({r['case_id'] for r in rs}))}. Rows used: {len(rs)}. Rows left out: {len(bad)}" + (f" ({'; '.join(sorted({r['status'] for r in bad}))[:300]})" if bad else "") + (f". Runs with some unusable model output, counted as they ended: {poor}" if poor else "") + ".", ""]
        apps = list(dict.fromkeys(r["approach"] for r in rs))
        out += ["| Measure | " + " | ".join(apps) + " |", "|---|" + "---|" * len(apps)]
        out += [f"| {m} | " + " | ".join(show([r for r in rs if r["approach"] == a and r["metric"] == m]) for a in apps) + " |" for m in metrics]
        # one run writes several metric rows that repeat its cost, so count each run once
        for label, key in [("seconds per run", "elapsed_seconds"), ("model calls per run", "model_calls"), ("input tokens per run", "input_tokens"), ("output tokens per run", "output_tokens")]:
            cells = []
            for a in apps:
                runs = {(r["case_id"], r["trial"], r["trace_path"]): num(r[key]) for r in rs if r["approach"] == a}
                v = [x for x in runs.values() if x is not None]
                cells.append(f"{sum(v) / len(v):.3g}" if v else "")
            if any(cells):
                out.append(f"| {label} | " + " | ".join(cells) + " |")
    (ROOT / "results/tables.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"results/tables.md: {len(by)} experiments, {len(rows)} rows")


if __name__ == "__main__":
    main()
