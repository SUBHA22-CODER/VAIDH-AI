# Test coverage, 26 December 2026

> **Update, 28 December 2026:** the suite now has **334 passed and 1 skipped**, on Windows 11 with the dataset. It includes 48 browser tests, which run with `pytest` when the `e2e` extra and Chrome are installed. The rest of this page describes the audit of 26 December. Its code coverage was not measured again.

**234 automated tests: 234 passed, 0 failed, 0 skipped** with the assignment dataset, on Python 3.13 and Linux. 142 existed before the audit and 92 were added. (Pytest counts each variation of a test.)

Without the dataset, as on GitHub, the tests that need it are skipped.

## Three kinds of test

| Kind | What answers in place of an AI model | What it can show |
|---|---|---|
| **Offline** | Simple rules (`mock`) | The software works: access, saving, recovery, checks. **It says nothing about how good a real model's answers are.** |
| **Fake reply** | A prepared model reply, often broken on purpose | The software copes with a bad model |
| **Real model** | Qwen3-1.7B and Qwen3-4B on this computer | The whole system runs with real models. One run is not a quality measurement. |

All 234 automated tests are of the first two kinds.

## Real-model check

One run through the web API, with the present code apart from the fix for bug 33. Raw data: [`results/audit/real_models.json`](../results/audit/real_models.json).

| Check | Result |
|---|---|
| Requests | 16 requests: 12 from the complete story, 4 extra. All were answered, with 44 model calls and **no fallback to rules**. |
| Reminder | One saved, for the right hearing (23 April), after a changed notice, a lost reply and a restart |
| A client's wrong date (18 April) | Kept as "unconfirmed" and not used |
| Farah asks for the Aster hearing date | Not answered |
| Research | 20 claims: 19 marked verified, 1 marked uncertain. **Nobody with legal training checked them.** |
| Times | A full brief 121 to 243 s, a short question 10 to 52 s. The first ones are too long, because tests ran on the same computer. |
| Claim checker, 10 labelled examples | 9 right. No unsupported claim was accepted. |
| Prompt optimiser, one round | A new prompt was promoted. See below. |

**What the promotion shows.** On the 12 development examples the score went from 11 to 12. On the 10 held-out examples it stayed at 8. So the new prompt was promoted because of **one example**. The safeguard worked as designed, but a gain that small can be chance.

## Code reached by the tests

81% of lines and branches, measured with coverage.py inside the test process, before the last two tests were added.

| Part | Reached |
|---|---|
| Approvals 96%, workflow runner 98%, watcher 92%, documents 96%, database 97% | The parts that act or save |
| Orchestration 93%, research 87 to 95%, memory 89 to 100%, web API 91%, model client 93% | |
| Command line 83%, prompt optimiser 97% | |
| `common/sandbox.py` 49%, `common/adapter.py` 61%, `common/proposed.py` 0% | The benchmark part. The tests start it as a separate program, which the tool does not see. `proposed.py` is run by them, but its share is **not measured**. |

## Browser

56 checks in Chromium, all passed: the whole story by clicking, four screen sizes (1360, 820, 390 and 320 pixels), a slow network, the server gone and back, three quick clicks send one question, reload during a question, a failed approval is not shown as done, keyboard order and visible focus. The axe scanner found no WCAG A or AA fault. A scanner finds only some accessibility problems, and no screen reader was used.

These checks are not part of `pytest`.

## Not tested

- macOS. (Windows 11 was tested on 28 December.)
- Real people using it, or a lawyer judging the answers
- Several hours of continuous use
- Firefox and Safari
