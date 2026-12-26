"""Score the saved memory answers again with experiments/scoring.py. No model is called and no answer is changed.

The first scorer compared dates as text, so "30 Mar 2026" was marked wrong. The original files are in results/earlier/t2_memory_text_scoring.
"""
import ast
import csv
import json
from pathlib import Path

from scoring import score_rows

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "results/experiments"


def labels() -> dict:
    """Accepted and outdated values, read from t2_memory.py so that there is one copy."""
    out = {}
    for n in ast.walk(ast.parse((ROOT / "experiments/t2_memory.py").read_text(encoding="utf-8"))):
        if isinstance(n, ast.Tuple) and len(n.elts) == 3 and isinstance(n.elts[0], ast.Constant) and isinstance(n.elts[1], ast.List):
            q, ok, old = (ast.literal_eval(e) for e in n.elts)
            out.setdefault(q, (ok, old))
    return out


def main() -> None:
    lab, new = labels(), {}
    for f in sorted((OUT / "t2_memory").glob("*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        rows, ms = score_rows([(a["question"], *lab[a["question"]], a["answer"]) for a in d["answers"]], d["context"]["text"])
        for a, b in zip(d["answers"], rows):
            if (a["correct"], a["in_context"], a["stale"]) != (b["correct"], b["in_context"], b["stale"]):
                print(f"{f.stem}: {a['question']} -> {a['answer']!r}: correct {a['correct']} -> {b['correct']}, in context {a['in_context']} -> {b['in_context']}, outdated {a['stale']} -> {b['stale']}")
        d["answers"] = rows
        f.write_text(json.dumps(d, indent=1, ensure_ascii=False), encoding="utf-8")
        for m in ms:
            new[(str(f.relative_to(ROOT)), m.name)] = m
    p = OUT / "t2_memory.csv"
    table = list(csv.DictReader(open(p, encoding="utf-8")))
    for r in table:
        if m := new.get((r["trace_path"], r["metric"])):
            r["value"], r["numerator"], r["denominator"] = m.value, m.numerator, m.denominator
    with open(p, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, list(table[0]))
        w.writeheader()
        w.writerows(table)


if __name__ == "__main__":
    main()
