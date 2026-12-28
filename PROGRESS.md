# Progress

Newest first. A phase is marked done only when it was run and checked.

## Status by task

| Task | Built | Tested offline | Measured with real models |
|---|---|---|---|
| 1 Orchestration | yes | yes | yes |
| 2 Memory and learning | yes | yes | yes |
| 3 Legal investigation | yes | yes | yes |
| 4 Proactive workflow | yes | yes | yes |
| 5 Evaluation and prompt improvement | yes | yes | yes |

## Validation status

| Check | Status | Evidence |
|---|---|---|
| Automated tests | VERIFIED | 334 passed, 1 skipped, Windows 11, 28 December. The audit of 26 December had 234. |
| Full engineering audit | VERIFIED | 33 bugs fixed, `docs/BUG_REPORT.md` |
| Experiments repeated after the audit | NOT DONE | One real-model run only, `docs/TEST_COVERAGE.md` |
| Fresh install from the ZIP | VERIFIED | README followed in an empty folder, Linux only |
| Web page, API, command line with real models | VERIFIED | `docs/RESULTS.md` |
| Corrected benchmark, 36 runs | VERIFIED | 8 of 12 against 2 of 12, `results/common/summary_equal.md` |
| Second benchmark with three added field names, 36 runs | VERIFIED | 11 of 12 against 2 of 12, `results/common/summary_names.md` |
| Five comparisons, ablation, four evaluators | VERIFIED | `docs/RESULTS.md` |
| Security review | VERIFIED | `docs/SECURITY_REVIEW.md` |
| bge-m3 query encoder | BLOCKED | The download host is not reachable from the test computer |
| Windows 11, offline rules | VERIFIED | Before the two versions were combined: 141 tests, run in groups; fast demo 7 of 7; web page driven in Chrome |
| Windows 11 with Gemini | VERIFIED | The app was used with Gemini. This shows that it runs, not how good the answers are. |
| Claim checker on Gemini, 72 unseen claims | VERIFIED | `docs/CLAIM_CHECKER.md`. No person has reviewed the labels. |
| Attacks on the claim checker | PARTIAL | 14 of 118 answered, 11 caught. The daily limit stopped the rest. |
| Question about left-out conditions | NOT MEASURED | Written, and switched off |
| macOS, Ollama | NOT TESTED | |

## Pending work

Only the applicant can do these: the handwritten report, the video, and the submission form.

## Known gaps

- Common case C09 fails. C03, C07 and C12 pass only since three field names were added from the checker's messages.
- Half of the true labelled claims are rejected or held back in research.
- Two programs using the models at once can time out.
- There is no real sign-in.

## Log

### 28 December 2026 (IST), Challenge page and corrections

- The Challenge page was added. A person can change a true claim, or let fixed rules make false versions of it, and see whether the checker notices.
- First attack run: 14 of 118 answered, 11 caught. Both claims with a left-out condition were missed. A second question for this is written, but switched off because it has not been measured.
- The Challenge page failed when Gemini refused a request, because the retries used up its call limit. It now says "No result". Fixed with a test.
- The System page said the models were ready when the daily limit was used up. It now shows the limit after the first refusal.
- `start_windows.bat` used the offline rules when no local model server was running, even with Gemini set in `.env`. Fixed. That choice was tested on Windows with four settings files; the full install through this file was not repeated.

### 27 December 2026 (IST), new claim checker

- The checker must now copy the deciding words and name what a claim changed before it gives a verdict.
- On 72 unseen claims it accepted 35 of 35 right claims and 1 of 37 wrong ones. The claims and labels were written with AI help and no person has reviewed them.

### 26 December 2026, engineering audit

- Every suspicion was first written as a test. 33 faults were real, and all are fixed. The most serious: with 8 people reading at once, up to half of the page reads failed, because threads shared one database connection without a lock.
- Two faults could hide behind a good result: an old court notice that arrived late became the current one, and a model that died during a prompt test led to an untested prompt being promoted.
- A first fix blocked a normal answer to the client. The older story tests caught it.
- Complete story with both real models: 44 calls, no fallback, one saved reminder.
- The optimiser promoted a new prompt for a gain of one example in twelve. That is allowed by the rules, but it is weak evidence.
- The assumptions behind the design are now listed with reasons in `docs/TECHNICAL_DECISIONS.md`.
- Not tested on Windows. The experiments in `docs/RESULTS.md` were not repeated.

### 26 December 2026 (IST), the two lines of work combined

- My Windows and Gemini work and the version-4 page were written separately. This joins them. Where both fixed the same fault, the Windows-tested fix was kept.
- The page is the version-4 design, with two things from my earlier page: a reply for one person is never shown to another, and Ctrl+Enter sends a question.
- The GitHub check failed on 5 tests. Four took the provider from the check's own settings, and one needs the dataset, which is not in the repository. Fixed in the tests.
- The combined version was tested on Linux with offline rules. It has not been run on Windows.

### 26 December 2026 (IST), web page redesign and Gemini

- The web page was redesigned. The five tabs and the API are unchanged. The parties' accounts are shown side by side, and replaced facts appear under the current one.
- Switching person while a question was running showed the first person's answer to the second. The page now discards it.
- On Windows, *Start over* failed after the restart event because a database connection stayed open. Fixed with a test that failed first.
- Gemini works as an optional model provider. One real request: 14 model calls, 7 claims, one step fell back to rules. This is a check that it runs, not a measurement.

### 26 December 2026 (IST), Windows check

- First run on Windows 11, Python 3.11, offline rules: 135 of 137 tests passed. Both failures were Linux-only steps in the tests (`pgrep`, a symbolic link).
- One of them hid a real fault: on Windows, a killed adapter left its worker running. Fixed.
- Text files were read with the Windows code page. Research question R01 was misread, and a rupee sign stopped the program. Files now name UTF-8.
- Two tests added, which failed first. Suite: 139. The reported measurements were made before these changes and were not repeated.

### 26 December 2026 (IST), web page redesigned

- The page now opens on the two parties' accounts, shows changed values next to each other, marks source words in yellow and sorts decisions by what needs a person. The engine and the results did not change.
- Corrected: offline mode no longer asks for a model server; an approval shows every field it saves; a checked claim no longer says "supported", because one wrong claim once passed the checks.
- A browser test covered every tab, the whole story, approval, refusals and errors, with offline rules. A saved answer from the real models was also displayed. The models themselves were not run again.

### 25 December 2026 (IST), text files on Windows

- Files were read in the computer's default text format. On Windows that is not UTF-8. With UTF-8 defaults turned off on Linux, 30 tests failed, including the whole story. Every read, write and child process now states UTF-8, and a test guards it.
- `start_windows.bat` added. It has not been run on Windows.

### 25 December 2026 (IST), memory scores corrected

- While preparing the report guide, reading the saved answers showed that the memory scorer marked right dates in another format as wrong. The scorer was fixed with tests that failed first, and the same saved answers were scored again. No model was run.
- Structured memory now ties with recent history on answers, 12 of 14. The earlier claim that it did better is withdrawn.
- `docs/HANDWRITTEN_REPORT_GUIDE.md` added. Moved out of the repository on 28 December: these were AI-prepared study notes.

### 25 December 2026 (IST), field names

- The applicant allowed the three field names. They were added for both systems with a test that failed first, and all 36 runs were repeated. The answer file was not opened. The earlier results are kept.
- The computer was slower this time, so the baseline timed out more often.

### 25 December 2026 (IST), final validation

- Two faults found by reading the experiment records: recall was limited to 12 facts, and the Task 1 single agent was not told the allowed search options. Both fixed, and both experiments repeated.
- Three faults found by using the fresh install with real models: a question about a court finding was answered from the action ledger, and two command-line errors showed a traceback. Fixed with tests that failed first.

### 24 December 2026, fixes before the final measurements

- Two serious access gaps were confirmed on a running server and fixed: a client could forge a court notice, and Farah could replace a document in Aster's matter.
- **CPU contention:** both model servers computing at once nearly stopped each other. Local calls now take turns. The affected run is in `results/invalid/cpu_contention/`.
- **First complete story with both real models:** 32 calls, none failed, one restart, one saved effect. Reading its answers showed two faults that no offline test had found. The brief opened with a sentence whose logic was backwards, and a client's date without a year was ignored. Both are fixed. The run is kept in `results/earlier/`.
- A timeout in the benchmark left a worker process running, which would have slowed the next case. Fixed with a test that failed first.
- Every experiment script was run once offline, to find crashes early.
- Suite: 128 passed. All measurements restarted on this code.

### 24 December 2026, review pass

- **Security review**, two leaks found and fixed: the receipt lookup did not check the matter, and the API treated a missing identity header as the junior associate. Details in [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md).
- Research answers now carry a "not legal advice" line. There was none before.
- 12 tests added for situations no test covered: partial failure, recovery, a lesson surviving a process restart, an instruction hidden in a document, unanswerable questions, partial words, long judgments, conflicting accounts, and the two leaks. Suite: 120 passed.
- All measurements restarted under *strict mode*, in one queue, one job at a time.

### 24 December 2026, model outage found

- The 4B model server had been killed for lack of memory (its prompt cache grew to 8 GB), and the 1.7B server was rejecting structured output because of a start-up flag.
- The application did what it was designed to do and fell back to rules. **The experiment scripts wrongly recorded those rows as measurements.**
- Fixed with strict mode (`VAIDH_LLM_STRICT=1`): an outage stops the experiment. Both models are checked before each one.
- The affected results are kept in `results/invalid/model_outage/` and are not used.

### 24 December 2026, unfair comparison found

- The first common-case benchmark gave the baseline less than the full system. Its results are kept in `results/invalid/unfair_benchmark/` and are not used. Reasons are in [docs/RESULTS.md](docs/RESULTS.md).
- The baseline now gets the same list of readable documents, the same step limit and the same handling of failed calls.

### Verified starting state of the review pass

| Check | Result |
|---|---|
| Tests | 108 passed (57 unit and failure, 51 integration) |
| Clean install following the README | worked: ingest, fast demo 7 of 7, one query |
| Evaluation-answer files | not in the project folder and not named in code, tests, scripts or documents |
| Placeholders (`TODO`, `NotImplementedError`) | none |
| Whole story, offline rules | passed under all three watching policies: one effect, one restart |
| Whole story, real models | **not yet completed** |
| Valid benchmark | **none** |
| Demo, command line and browser with real models | **not yet run** |

### Phases 1 to 9 of the implementation prompt

Foundation, memory, orchestration, investigation, workflows, evaluation, API and dashboard, command line and experiments were built and pass their offline tests.
