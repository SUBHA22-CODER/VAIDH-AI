"""Run the experiments listed in configs/experiment_default.yaml, one at a time.

python scripts/run_experiments.py                 every step (about two hours on a 4-core CPU)
python scripts/run_experiments.py ablation t1     only these steps
python scripts/run_experiments.py --collect       only rebuild results/results.csv
"""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("steps", nargs="*")
    p.add_argument("--config", default=str(ROOT / "configs/experiment_default.yaml"))
    p.add_argument("--collect", action="store_true")
    a = p.parse_args()
    cfg = yaml.safe_load(Path(a.config).read_text(encoding="utf-8"))
    env = {**os.environ, **{f"VAIDH_{k}": str(v) for k, v in cfg["settings"].items()}}
    names = [s["name"] for s in cfg["steps"]]
    if bad := set(a.steps) - set(names):
        p.error(f"unknown steps {sorted(bad)}; choose from {names}")
    failed = []
    for s in [] if a.collect else [s for s in cfg["steps"] if not a.steps or s["name"] in a.steps]:
        t = time.time()
        print(f"-- {s['name']}", flush=True)
        try:
            code = subprocess.run([sys.executable, str(ROOT / "experiments" / s["args"][0]), *s["args"][1:]], env=env, cwd=ROOT, timeout=cfg["timeout_seconds"]).returncode
        except subprocess.TimeoutExpired:
            code = "timeout"
        print(f"-- {s['name']} exit {code} after {time.time() - t:.0f}s", flush=True)
        if code != 0:
            failed.append(s["name"])
    subprocess.run([sys.executable, str(ROOT / "experiments/collect.py")], cwd=ROOT, env=env, check=True)
    print("failed steps: " + (", ".join(failed) or "none"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
