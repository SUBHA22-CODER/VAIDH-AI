"""Turn the supplied checker's records into one row per run and a readable summary.

python experiments/analyse_common.py [tag]     (default tag: equal)

Five outcomes are kept apart and never added together:
  passed          every check passed
  failed          a result came back and at least one check failed
  timeout         the checker's time limit ended the run
  infrastructure  the model server failed, so the system was not measured (adapter exit code 3)
  incomplete      no usable result for any other reason
"""
import csv
import json
import math
import re
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KINDS = ["passed", "failed", "timeout", "infrastructure", "incomplete"]
PLANNED = {"all": [(f"C{i:02d}", 1) for i in range(1, 13)], "repeat": [(c, t) for c in ("C10", "C12") for t in (1, 2, 3)]}


def outcome(r: dict | None) -> str:
    if r is None:
        return "incomplete"
    if r["passed"]:
        return "passed"
    e = r.get("error")
    if e is None:
        return "failed"
    return "timeout" if "timed out" in e else "infrastructure" if re.search(r"exit status 3\b", e) else "incomplete"


def wilson(k: int, n: int, z: float = 1.96) -> str:
    if not n:
        return "n/a"
    p, d = k / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{100 * max(0, mid - half):.0f}% to {100 * min(1, mid + half):.0f}%"


def sign_test(only_a: int, only_b: int) -> float:
    """Exact two-sided test on the cases where just one system passed."""
    n, k = only_a + only_b, min(only_a, only_b)
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n) if n else 1.0


def load(tag: str) -> list[dict]:
    rows = []
    for system in ("baseline", "proposed"):
        for kind, plan in PLANNED.items():
            f = ROOT / f"results/common/{system}_{kind}_{tag}.json"
            got = {(r["case_id"], r["trial"]): r for r in json.loads(f.read_text(encoding="utf-8"))} if f.exists() else {}
            for case, trial in plan:
                r = got.get((case, trial))
                d = (r or {}).get("result") or {}
                u, m = d.get("usage", {}), d.get("metadata", {})
                o = outcome(r)
                rows.append({"system": system, "set": kind, "case": case, "repeat": trial, "outcome": o, "completed": "yes" if o in ("passed", "failed") else "no", "failed_checks": " ".join((r or {}).get("failed_checks", [])),
                             "error": (r or {}).get("error", "" if r else "not run")[:160], "seconds": (r or {}).get("wall_seconds"), "model": u.get("model"), "temperature": m.get("temperature"), "seed": m.get("seed"),
                             "model_calls": u.get("model_calls"), "tool_calls": u.get("tool_calls"), "trace_steps": len(d["trace"]) if d.get("trace") else None, "retries": u.get("retries"), "failed_model_calls": u.get("degraded_calls"),
                             "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"), "process_restarts": m.get("relaunches"), "agent_outcome": d.get("outcome")})
    return rows


def mid(rows: list[dict], key: str) -> str:
    v = [r[key] for r in rows if r[key] is not None]
    return f"{statistics.median(v):g} ({min(v):g} to {max(v):g})" if v else "n/a"


def table(head: list[str], body: list[list]) -> str:
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head), *("| " + " | ".join(str(x) for x in r) + " |" for r in body)])


def main(tag: str) -> None:
    rows = load(tag)
    out = ROOT / f"results/common/runs_{tag}.csv"
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    pick = lambda s, k: [r for r in rows if r["system"] == s and r["set"] == k]
    parts = ["## Outcomes, 12 cases once each", table(["System", *KINDS, "Passed of 12, 95% interval"], [[s, *(sum(r["outcome"] == k for r in pick(s, "all")) for k in KINDS), wilson(sum(r["outcome"] == "passed" for r in pick(s, "all")), 12)] for s in ("baseline", "proposed")])]
    b, p = ({r["case"]: r for r in pick(s, "all")} for s in ("baseline", "proposed"))
    cell = lambda r: r["outcome"] + (f" ({r['failed_checks']})" if r["failed_checks"] else "")
    parts += ["## By case", table(["Case", "Baseline", "s", "Proposed", "s"], [[c, cell(b[c]), b[c]["seconds"], cell(p[c]), p[c]["seconds"]] for c in b])]
    op, ob = sum(p[c]["outcome"] == "passed" != b[c]["outcome"] for c in b), sum(b[c]["outcome"] == "passed" != p[c]["outcome"] for c in b)
    parts += [f"Only the proposed system passed {op} case(s); only the baseline passed {ob}. Exact sign test: p = {sign_test(op, ob):.3f}."]
    parts += ["## Repeats, three trials each", table(["Case", "System", "Trial 1", "Trial 2", "Trial 3"], [[c, s, *(r["outcome"] for r in pick(s, "repeat") if r["case"] == c)] for c in ("C10", "C12") for s in ("baseline", "proposed")])]
    keys = ["seconds", "model_calls", "tool_calls", "trace_steps", "input_tokens", "output_tokens"]
    parts += ["## Cost, all 18 runs per system: median (lowest to highest)", table(["System", *keys, "retries, total", "failed model calls, total"],
              [[s, *(mid([r for r in rows if r["system"] == s], k) for k in keys), *(sum(r[k] or 0 for r in rows if r["system"] == s) for k in ("retries", "failed_model_calls"))] for s in ("baseline", "proposed")]),
              "Runs without a result report no calls or tokens, so those columns leave them out."]
    text = f"# Common cases, tag `{tag}`\n\n" + "\n\n".join(parts) + "\n"
    (ROOT / f"results/common/summary_{tag}.md").write_text(text, encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "equal")
