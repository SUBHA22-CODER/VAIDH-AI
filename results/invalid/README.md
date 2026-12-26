# Records that must not be used as results

They are kept because they show what went wrong. Nothing in `results/results.csv` comes from here.

| Folder | What it is | Why it is invalid |
|---|---|---|
| `unfair_benchmark/` | **INITIAL BENCHMARK, INVALID FOR PERFORMANCE COMPARISON** | The baseline was handicapped: it was not given the list of readable documents, it had a lower step limit, a word in the search box ("matter") returned nothing, and one failed model call counted as giving up. |
| `model_outage/` | First experiment queue | The 4B server had been killed and the 1.7B server rejected structured output. Rules answered instead, and the rows were labelled "measured". |
| `cpu_contention/` | Start of the second queue: the first request of the story | Both model servers computed at once on four cores and nearly stopped. 4 of 17 model calls timed out, and the brief took 422 seconds. Calls to local models now take turns. |
