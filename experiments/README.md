# Experiments

Run them with `python scripts/run_experiments.py`. Commands and settings are in `configs/experiment_default.yaml`.

- `traces/`: 28 real runs and 6 altered copies (names starting with T), frozen before any evaluator ran. The baseline traces come from the first benchmark, in which the baseline was handicapped (see `docs/RESULTS.md`). They remain valid as traces to judge.
- `trace_labels.json`: whether each run truly failed, with the reason. **Not blind:** the labels were written after the official pass or fail results had been seen, and before any evaluator ran. They follow the goal and final state, so they differ from the official checker where only a field name was wrong.
- `analyse_common.py`: turns the checker's records into one row per run, and keeps wrong answers, timeouts and outages apart.
- `cases_custom.json`: two stress cases of our own, never shown to the prompt optimiser.
