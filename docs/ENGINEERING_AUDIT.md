# Engineering audit, 26 December 2026

**In one sentence:** the design was sound, but the web server was unsafe when several people used it at once, and unusual input or timing could give wrong results. Those faults are fixed.

## What was done

| Step | How |
|---|---|
| Starting point | Commit `93818c3`: 142 tests passed, a clean install worked, the browser flow passed |
| Reading | All application code. The benchmark helper code was read only in part, because recorded results depend on it, and it was not changed. |
| Static checks | ruff, pyright, bandit, pip-audit |
| Attacks | Malformed, huge and hostile input to every route that writes. The wrong person on each route. |
| Failures | Model off, model replying nonsense, model dying halfway, full disk, server killed (`kill -9`) in the middle of the story, two programs on one database |
| Load | 1, 4, 8 and 16 requests at once, before and after the fixes |
| Browser | Four screen sizes, slow network, no server, double clicks, reload during a question, keyboard only, an accessibility scanner |
| Real models | One complete story and one prompt test with Qwen3-1.7B and 4B |

Every suspicion was first turned into a test. Only what failed was fixed, with the smallest change that made it pass. No new features were added and the architecture is the same.

## What it found

33 bugs, all fixed: [BUG_REPORT.md](BUG_REPORT.md). Four patterns explain most of them:

1. **One shared database connection.** SQLite was assumed to handle many threads by itself. It protects the file, but not two threads that read through one connection (16, 31).
2. **Check, then act.** A check and the write it protects were separate steps, so something could happen in between (17, 18).
3. **Trusting the shape of things.** Requests, model replies, dates and document ids were used before they were checked (01, 02, 11, 22, 27).
4. **Asking who, but not what they may do.** Some routes asked for a name and then did not use it (04, 05, 09, 33).

## Static checks

| Tool | Result |
|---|---|
| ruff | Three real small findings (unused imports and a name), fixed. An unused file, `schemas/matter.py`, was removed. |
| pyright | About 85 messages remain. Most say that a database row could be missing where the code has just made sure it is there. Each kind was looked at. They were **not** silenced, and are honest technical debt. |
| bandit | Only notes about SQL built from fixed fragments. See [SECURITY_AUDIT.md](SECURITY_AUDIT.md). |
| pip-audit | No known vulnerabilities |

## Improvements made along the way

- Unexpected errors are written to the server window with the request and step, and the reader gets a plain message.
- The server finishes interrupted work when it starts.
- `scripts/load_test.py` makes the load test repeatable.
- The assumptions behind the design are written down in [TECHNICAL_DECISIONS.md](TECHNICAL_DECISIONS.md#assumptions).

## Not done

- No test on Windows of this version. The Windows-specific code was not changed.
- No run of many hours.
- The recorded experiments were not repeated.
- No independent reviewer.
