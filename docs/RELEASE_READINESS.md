# Release readiness, 26 December 2026

> **Update, 28 December 2026:** 334 tests passed and 1 was skipped, on Windows 11. The app now uses Gemini. The table below is the audit of 26 December, unless a row says otherwise.

**Ready to submit as a student prototype on one computer. Not ready for real clients or for a network, because there is no sign-in.**

| Check | Status | What was run |
|---|---|---|
| The application starts | PASS | Started by command, in tests and in a fresh install |
| Backend tests | PASS | 234 of 234 |
| Web page | PASS | 56 browser checks. There is no build step. |
| Command line | PASS | Tests, and commands in a fresh install |
| Web API | PASS | Tests, plus load of up to 16 requests at once with no errors |
| All five tasks | PASS | Offline demo, 7 of 7, and one complete real-model run |
| Memory survives a restart | PASS | The server was killed, and memory was identical afterwards |
| Citations are checked | PASS | Invented and altered quotes are refused |
| Approval cannot be skipped | PASS | Chat message, wrong person, changed action, old document version |
| No duplicate actions | PASS | Lost reply, restart, eight approvals at once, two programs |
| Recovery after a crash | PASS | `kill -9` during the story |
| Prompt safeguards | PASS | Worse prompts, and scores from an outage, are refused |
| Evaluation answers protected | PASS | Not opened, not named in code, guarded by a test |
| No critical security or data fault known | PARTIAL | None open except **no sign-in**, accepted for a local demo |
| Regression tests | PASS | Every fixed bug has one that failed first |
| Fresh install | PASS | Linux, Python 3.11 and 3.13 |
| Windows 11 | PASS | Tested on 28 December: automated tests, and the app with Gemini |
| Experiments repeated after the fixes | NOT TESTED | RESULTS.md shows runs from before the audit |
| Documents match the software | PASS | Numbers and commands checked against the runs above |
| Limits are stated | PASS | [LIMITATIONS.md](LIMITATIONS.md) |

## Known risks at a demonstration

1. A full brief with local models takes about two minutes on a computer without a graphics card. Start it before you talk, or use the offline rules and say so.
2. If a model server is off, the page says that simple rules answered. Check the line at the top of the page first.
3. The free Gemini key has a daily limit. When it is used up, simple rules answer.
4. Run the final version once on the computer you will use.
