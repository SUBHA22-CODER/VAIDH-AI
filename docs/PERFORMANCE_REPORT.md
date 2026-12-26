# Performance report

Measured 26 December 2026 on one computer with 4 processor cores and 15 GB of memory, using `scripts/load_test.py`. Client and server ran on the same computer. Each row is **one run**, so small differences mean nothing.

**These numbers use the offline rules, not an AI model.** They measure the software itself: the web server, database, search and checks. Times with real models are at the end.

## Before and after the audit

| Test | At once | Errors before | Errors now | Median before | Median now | Per second before | Per second now |
|---|---|---|---|---|---|---|---|
| Short question | 1 | 0 of 100 | 0 | 5.9 ms | 6.9 ms | 154.2 | 134.3 |
| Brief with research | 1 | 0 of 20 | 0 | 166.1 ms | 165.4 ms | 6.1 | 6.1 |
| Short question | 4 | 0 of 100 | 0 | 85.7 ms | 68.1 ms | 46 | 57.7 |
| Short question | 16 | 0 of 100 | 0 | 347.2 ms | 275.8 ms | 45.9 | 58 |
| Brief with research | 4 | 0 of 20 | 0 | 733.1 ms | 712.2 ms | 5.3 | 5.5 |
| Read the matter page | 8 | 102 of 200 | 0 | 30.3 ms | 14.3 ms | 203.9 | 487.8 |
| Read memory | 8 | 43 of 200 | 0 | 42.9 ms | 13.8 ms | 203.5 | 530.8 |
| Reads while briefs run | 8 | 5 of 100 | 0 | 161.7 ms | 154.6 ms | 49.1 | 50.9 |

The old errors came from one fault: threads shared a database connection without a lock (bug 31). The failed reads also explain part of the old speed, so the two are not a fair speed race.

## The present code

| Test | Calls | At once | Mean ms | Median | P95 | P99 | Per second | Errors | CPU cores | Memory MB | Open files |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Short question | 100 | 1 | 7.4 | 6.9 | 9.9 | 37.7 | 134.3 | 0 | 0.81 | 104.2 | 15 |
| Brief with research | 20 | 1 | 164.9 | 165.4 | 172.2 | - | 6.1 | 0 | 3.95 | 131.3 | 15 |
| Short question | 100 | 4 | 68.3 | 68.1 | 74.2 | 79.5 | 57.7 | 0 | 1.09 | 131.3 | 18 |
| Short question | 100 | 16 | 255.8 | 275.8 | 277.7 | 300.2 | 58 | 0 | 0.99 | 131.5 | 30 |
| Brief with research | 20 | 4 | 669.9 | 712.2 | 752.7 | - | 5.5 | 0 | 3.95 | 131.6 | 30 |
| Read the matter page | 200 | 8 | 16 | 14.3 | 34.6 | 50.8 | 487.8 | 0 | 1.29 | 134.2 | 30 |
| Read memory | 200 | 8 | 14.4 | 13.8 | 17.7 | 22.3 | 530.8 | 0 | 0.64 | 134.2 | 30 |
| Reads while briefs run | 100 | 8 | 142.1 | 154.6 | 392.5 | 454.6 | 50.9 | 0 | 3.89 | 134.7 | 22 |
| Add a document of 10,000 characters | 3 | 1 | 5.3 | 5 | 6.2 | - | 184.9 | 0 | 3.7 | 134.7 | 22 |
| Add a document of 100,000 characters | 3 | 1 | 20.8 | 20.8 | 20.9 | - | 48 | 0 | 2.08 | 135.1 | 22 |
| Add a document of 190,000 characters | 3 | 1 | 39 | 37.8 | 43.1 | - | 25.6 | 0 | 0.94 | 135.8 | 22 |
| Short question after the large documents | 30 | 1 | 426.5 | 355.1 | 386.6 | - | 2.3 | 0 | 0.99 | 143.4 | 15 |
| Short question by a client, after them | 30 | 1 | 170.3 | 171.1 | 172.5 | - | 5.9 | 0 | 0.99 | 143.4 | 15 |

- "Open files" counts everything the server process holds open. It stayed between 15 and 30. On the old code it reached 114.
- P99 is given only where there were at least 100 calls.
- The database uses one connection for each program, so connections do not grow with load.

## What limits it

1. **One question at a time.** With 16 people asking at once, each waits for the others: the median rises from 7 ms to 276 ms, and throughput stays near 58 a second. Page reads do not join that queue, but they slow down while briefs are being prepared (median 155 ms).
2. **Very long documents.** After nine test documents with 900,000 characters in total, a short question took 355 ms, not 7. The answer is compared with every record its reader may not see, and that check grows with the text. The supplied matter is far smaller.
3. **Search is the heavy part** of a brief, and uses all four cores.

No timeout or crash was seen, and memory rose from 104 to 143 MB over the whole run. This was a short test of a few minutes. A run of many hours was **not** done.

The 14 main text patterns were also given 14 kinds of hostile text, up to 200,000 characters. None took longer than 0.3 seconds.

## With real models

Qwen3-1.7B and Qwen3-4B, no graphics card, one run ([raw data](../results/audit/real_models.json)). Software tests ran on the same computer at the start, so the longest times are too long.

| Work | Time | Model calls |
|---|---|---|
| Short question | 10 and 52 s | 1 and 3 |
| Brief with research | 121, 141 and 243 s | 10 or 11 |
| Reviewing two new documents | 80 s | not recorded |
| Reminder, approval, "was it saved?" | under 0.1 s | 0 |

The models take almost all of the time. The software's own share is under 0.2 seconds.

## Run it yourself

Start the server with its own folder, because the test adds documents and questions. Then, in a second window:

```bash
python scripts/load_test.py --url http://127.0.0.1:8000 --out load.json
```

Raw numbers: [`results/audit/`](../results/audit/).
