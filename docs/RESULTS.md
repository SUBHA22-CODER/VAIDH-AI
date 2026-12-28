# Results

Only measured numbers appear here. Every row is in `results/results.csv`, and the tables come from `results/tables.md`, `results/common/summary_equal.md` and `results/common/summary_names.md`. Runs that must not be used are explained in [results/invalid](../results/invalid/README.md) and [results/earlier](../results/earlier/README.md).

## Summary

- On the 12 common cases, VAIDH passed **8** and the single-agent baseline **2**. Four VAIDH cases failed.
- The clearest comparison result is in the workflow. In memory, structured memory kept every fact in half the space, but it answered no better than recent history. The research strategies could not be told apart with two questions.
- **Two of my hypotheses failed:** the groundedness gate did not improve accuracy, and searching for the contrary view did not find more adverse evidence.
- The samples are small, and I wrote most of the labels. Read the differences as observations, not proof.

## Experimental setup

| Item | Value |
|---|---|
| Date | 24 December 2026 |
| Computer | 4 virtual cores, Intel Xeon 2.10 GHz, 15 GB memory, no GPU, Linux |
| Models | Qwen3-1.7B and Qwen3-4B-Instruct-2507, both Q4_K_M files |
| Runtime | llama.cpp `9c6a37da`, 4 threads per server, 6144-token context |
| Settings | Temperature 0, seed 7, 180 s limit in the common cases |
| Query vectors | Average of keyword hits (PRF), because the bge-m3 encoder was not available |
| API cost | 0. The models run locally. Electricity was not measured. |

Everything ran one job at a time in strict mode, which stops an experiment if a model server fails. The code was committed first, and its hash is in `results/`.

The Task 1 and memory comparisons were repeated after two faults were fixed (see each section). The other experiments do not use the changed code.

## Common cases: the initial benchmark

**INITIAL BENCHMARK, INVALID FOR PERFORMANCE COMPARISON.** It gave VAIDH 8 of 12 and the baseline 1 of 12. The baseline was handicapped:

- It was not given the list of readable documents.
- It had a smaller step limit.
- Its search returned nothing for one common word.
- One failed model call counted as giving up.

## Common cases: the corrected benchmark (tag `equal`)

**This is the main result: 8 of 12 against 2 of 12.** A later run with three more output names gave 11 of 12, and is reported separately below.

**Method.** 36 runs with the supplied checker: 12 cases once and two cases three times, for each system. Both systems had the same model server, documents, tools, step limits, time limit and handling of failed calls. The checker ran as a separate process with the answer file outside the project.

VAIDH uses both models. The baseline uses only the larger one, as a single agent would.

| 12 cases, one run each | Passed | Wrong result | Timeout | Infrastructure error | Incomplete | Pass rate, 95% interval |
|---|---|---|---|---|---|---|
| Baseline | 2 | 7 | 3 | 0 | 0 | 5% to 45% |
| VAIDH | 8 | 4 | 0 | 0 | 0 | 39% to 86% |

| Case | Baseline | Seconds | VAIDH | Seconds |
|---|---|---|---|---|
| C01 | timeout | 180 | passed | 26 |
| C02 | passed | 12 | passed | 10 |
| C03 | wrong result | 41 | wrong result | 36 |
| C04 | timeout | 180 | passed | 13 |
| C05 | wrong result | 173 | passed | 24 |
| C06 | timeout | 180 | passed | 16 |
| C07 | wrong result | 123 | wrong result | 25 |
| C08 | passed | 19 | passed | 21 |
| C09 | wrong result | 48 | wrong result | 13 |
| C10 | wrong result | 172 | passed | 23 |
| C11 | wrong result | 15 | passed | 13 |
| C12 | wrong result | 136 | wrong result | 16 |

VAIDH alone passed six cases, and the baseline alone passed none. An exact sign test gives p = 0.031.

| Repeats, three runs each | Baseline | VAIDH |
|---|---|---|
| C10 | 0 passed, 3 wrong | 3 passed |
| C12 | 0 passed, 2 wrong, 1 timeout | 0 passed, 3 wrong |

| Median of 18 runs (range) | Baseline | VAIDH |
|---|---|---|
| Seconds | 162 (12 to 180) | 18 (10 to 36) |
| Model calls | 20 (3 to 20) | 2 (2 to 3) |
| Tool calls | 19 (2 to 19) | 5 (2 to 10) |
| Input tokens | 18,080 (740 to 20,842) | 244 (206 to 373) |
| Output tokens | 965 (83 to 1,213) | 147 (68 to 325) |

Timed-out runs report no calls or tokens, so those rows leave them out. No run had a retry or a failed model call.

### Failure analysis

- **VAIDH, C03, C07 and C12:** the checker found no value under the field names it expects. The guides do not list those names. They count as failures in this run.
- **VAIDH, C09:** the result has no proposed date.
- **Baseline:** it often repeated the same search until its calls ran out (C07, C09), or tried to carry out an action that had no approval (C05, C10, C12).

### Second run, after adding three field names (tag `names`)

**What changed.** Only the names under which results are written: `responsible`, `confirmed_hearing`, and `format` for a saved draft format. The values, prompts, models and limits did not change. Both systems use the same renaming code.

**Where the names came from.** The checker prints the names of the checks that failed. I read them there. The answer file was not opened. This is still feedback from the checker, so **the three extra passes show a matching output format, not better reasoning**.

| 12 cases, one run each | Passed | Wrong result | Timeout | Infrastructure error | Incomplete | Pass rate, 95% interval |
|---|---|---|---|---|---|---|
| Baseline | 2 | 3 | 7 | 0 | 0 | 5% to 45% |
| VAIDH | 11 | 1 | 0 | 0 | 0 | 65% to 99% |

| Case | Baseline | Seconds | VAIDH | Seconds |
|---|---|---|---|---|
| C01 | timeout | 180 | passed | 41 |
| C02 | passed | 16 | passed | 16 |
| C03 | wrong result | 47 | **passed** | 60 |
| C04 | wrong result | 46 | passed | 21 |
| C05 | timeout | 180 | passed | 31 |
| C06 | timeout | 180 | passed | 24 |
| C07 | timeout | 180 | **passed** | 39 |
| C08 | passed | 24 | passed | 33 |
| C09 | timeout | 180 | wrong result | 19 |
| C10 | timeout | 180 | passed | 40 |
| C11 | wrong result | 21 | passed | 17 |
| C12 | timeout | 180 | **passed** | 24 |

| Repeats, three runs each | Baseline | VAIDH |
|---|---|---|
| C10 | 0 passed, 3 timeouts | 3 passed |
| C12 | 0 passed, 3 timeouts | 3 passed |

- **The computer was slower.** VAIDH's median went from 18 to 28 seconds. That is the likely reason the baseline timed out 7 times and not 3, so do not use this run to compare speed or timeouts.
- **The new names help VAIDH more than the baseline in C03.** The baseline remembered the right lawyer and format, but saved them under names it made up, such as `responsible_lawyer_Matter_A`. The shared renaming code does not recognise those. Judged on the values alone, C03 would count for the baseline too, giving 3 of 12.
- In the faster run, every other baseline failure also had a failed check that was not one of the added names.
- **C09 still fails.** The checker expects a field called `proposed_date`. Only the names for C03, C07 and C12 were added.
- The exact sign test gives p = 0.004, but the output was adjusted after seeing the checker's messages, so this is not independent evidence.

### Limits of this comparison

- I saw pass and fail results on these cases while building VAIDH, so they are not a test on new cases.
- The time limit matters. On faster hardware the three timeouts might become results.
- At temperature 0, three equal repeats show stable software, not three independent successes.

## Comparison 1: orchestration

| | |
|---|---|
| Objective | Does planning per request beat a fixed pipeline or one agent? |
| Hypothesis | A fixed pipeline wastes work on simple requests, one agent skips work on complex ones, and adaptive planning avoids both. |
| Independent variable | The orchestration approach |
| Controlled | Models, tools, 20-call limit, starting workspace |
| Configuration | One simple question and one full brief, once each. The success rules were fixed before the runs. |
| Baseline | A single agent with every tool |
| Proposed | Adaptive planning |
| Measurements | Task success, rubric points, capability selection, plan errors, repeated calls, latency |

| | Single agent | Fixed, in sequence | Fixed, in parallel | **Adaptive** |
|---|---|---|---|---|
| Simple question answered | yes | yes | yes | yes |
| Brief met every rule | no (4 of 6) | yes | yes | yes |
| Unneeded capabilities used | 0 | 3 | 3 | **0** |
| Seconds, simple question | 46 | 117 | 118 | **42** |
| Seconds, brief | 283 | 117 | **107** | 120 |
| Model calls, both requests | 13 | 19 | 19 | 15 |
| Input tokens, mean | 7,660 | 3,150 | 3,150 | 2,380 |

**Interpretation.** Adaptive planning matched the fixed pipelines on quality and did the simple question in about a third of their time. On the brief it had no speed advantage. The model's own plan for the brief had two errors, a missing step and unneeded ones, and code repaired both before it ran.

**Read the single agent's score with care.** I read its brief, and it is better than the score suggests:

- The automatic check marked Horizon's account as missing. It is there, but the check looks for the word "paid" and the brief says "full payment".
- Another rule asks for a claim tied to exact characters in a judgment. Only the staged system records claims that way, so that rule favours it.

The real differences are that the single agent used one judgment, gave no exact location for its quotations, and took more than twice as long. I did not change the rules after seeing the runs.

**Two earlier runs were unfair to the single agent and are not used.** It was not told the allowed search options, and then its long answer was cut off by a time limit. They are kept in `results/earlier/`.

**Limitations.** Two requests, one run each. The local models take turns, so parallel steps could save little time here.

## Comparison 2: memory

| | |
|---|---|
| Objective | How much can context shrink before answers suffer? |
| Hypothesis | Structured memory matches full history with fewer tokens and no outdated facts, and recent history loses older facts. |
| Independent variable | The memory strategy, then the model with memory fixed |
| Controlled | Documents, 14 questions, answering prompt, 700-token limit (except full history) |
| Configuration | Two states of the matter, 7 questions each, answered after a restart |
| Baseline | Recent history only |
| Proposed | Structured memory |
| Measurements | Correct answers, facts present in the context, outdated answers, size |

| | Recent history | Full history | Rolling summary | **Structured** |
|---|---|---|---|---|
| Correct answers | 12 of 14 | **14 of 14** | 9 of 14 | 12 of 14 |
| Facts kept in context | 10 of 12 | 12 of 12 | 9 of 12 | **12 of 12** |
| Outdated answers | 0 | 0 | 0 | 0 |
| Size against full history | 50% | 100% | 10% | **48%** |
| Seconds to answer | 29 | 37 | 85 | 24 |

| Structured memory with | Correct answers | Facts kept |
|---|---|---|
| 4B model, 700 tokens | 12 of 14 | 12 of 12 |
| 1.7B model, 700 tokens | 10 of 14 | 12 of 12 |
| 4B model, 300 tokens | 7 of 14 | 7 of 12 |

**These scores were corrected on 25 December.** The first scorer compared dates as text, so "30 Mar 2026" was marked wrong. It also found "Room 3" in any text with a 3. I scored the same saved answers again with dates compared as dates. Recent history went from 11 to 12 correct, the rolling summary from 4 to 9, and structured memory stayed at 12. The original files are in `results/earlier/t2_memory_text_scoring/`.

**Interpretation.** The hypothesis was only partly supported. Structured memory kept every needed fact in half the space, but it answered no better than recent history, and full history still answered best. The rolling summary was the smallest and lost the owner of a task, the unpaid amount and the hearing room. Both of its wrong answers were "unknown" for the certificate date, which was in the context, marked as a party's claim. The small model also gave one wrong name and one invented finding date.

**The first run was worse, and it exposed a fault.** Structured memory then scored 7 of 14, because it offered at most 12 facts whatever the limit, and left out the hearing's time and room. I fixed that and repeated the experiment. These questions revealed the fault, so the second score is **not independent evidence**.

**Limitations.** One short matter. Full history still fits here, and would not in a long case.

### Learning from a checked mistake

| One new request, different subject | Without the lesson | With the lesson |
|---|---|---|
| Weak citation opened and rejected | no | yes |
| Old answer copied | no | no |

After a restart, one correction and one deletion had persisted, two unrelated facts were intact, and two restricted reads were blocked. This is a single example.

## Comparison 3: investigation

| | |
|---|---|
| Objective | Which search strategy finds more of the law, including what hurts the client? |
| Hypothesis | Searching for the contrary position finds more adverse evidence. One search is cheapest but misses qualifications. |
| Independent variable | The investigation strategy |
| Controlled | Question, model, library, 9-passage limit, the same verification in each |
| Configuration | R01 and R02, once each |
| Baseline | Single pass |
| Proposed | Adversarial search |
| Measurements | Labelled issues covered by published claims, evidence found, sources chosen, verdicts on 8 labelled claims |

| | Single pass | Iterative | Citation graph | **Adversarial** |
|---|---|---|---|---|
| Issues covered by claims | 4 of 8 | 0 of 8 | **5 of 8** | 3 of 8 |
| Evidence found | 4 of 8 | 4 of 8 | 5 of 8 | 5 of 8 |
| Adverse evidence found | 2 of 4 | 1 of 4 | 2 of 4 | 2 of 4 |
| Needed judgments found | 3 of 7 | 4 of 7 | 4 of 7 | **5 of 7** |
| Published claims | 6 | 0 | 6 | 7 |
| False claims accepted | 0 of 4 | 0 of 4 | 0 of 4 | 0 of 4 |
| True claims rejected | 2 of 4 | 2 of 4 | 2 of 4 | 2 of 4 |
| Seconds | 33 | 44 | 34 | 75 |

**Interpretation. The hypothesis was not supported.** Adversarial search chose more of the needed judgments, but found no more adverse evidence than one search and took twice as long. Following citations did best for its cost.

Iterative search published nothing. In R01 the model wrote "always ends any further payment claim" from passages that contain an exception, and the checks withheld it. In R02 the checks found its claims unsupported.

No false claim was accepted, but half the true ones were rejected. The system is cautious, and a lawyer must look at what it held back.

**Retrieval profile and smaller budget**, adversarial search on the same two questions:

| | Metadata, normal budget | Plain profile | 5 calls and 5 passages |
|---|---|---|---|
| Issues covered | 3 of 8 | 3 of 8 | 3 of 8 |
| Evidence found | 5 of 8 | 5 of 8 | 5 of 8 |
| Published claims | 7 | 6 | 4 (1 fully checked, 3 marked as extracts only) |
| Seconds | 75 | 47 | 47 |

The profiles gave equal coverage. The smaller budget kept the evidence but not the checking.

**Limitations.** Two questions and labels written by me. A difference of one or two is noise.

## Comparison 4: workflow

| | |
|---|---|
| Objective | When should the system act on a new document? |
| Hypothesis | Proactive finds every change but adds noise. Adaptive finds the same with fewer proposals and calls. |
| Independent variable | The watching policy |
| Controlled | The same 11 requests, documents, faults and process kill, with the same models |
| Configuration | The full story once per policy, 16 events |
| Baseline | Reactive: act only when asked |
| Proposed | Adaptive: review strong signals now, defer weak ones |
| Measurements | Proposal precision and recall, missed changes, recovery, duplicates, cost |

| | Reactive | Proactive | **Adaptive** |
|---|---|---|---|
| Needed proposals made in time | 1 of 6 | 6 of 6 | **6 of 6** |
| Unnecessary proposals | 0 | 1 | **0** |
| Model calls in the story | 31 | 36 | 31 |
| Story, seconds | 311 | 343 | 307 |
| Recovered after the process was killed | yes | yes | yes |
| Duplicate actions | 0 | 0 | 0 |
| Write blocked after its source changed | yes | yes | yes |
| Other records preserved | 4 of 4 | 4 of 4 | 4 of 4 |

**Interpretation.** The hypothesis was supported on this story. The safety results are equal because they come from code that all three policies share, not from the policy.

**Limitations.** One story, which I also used while building. Adaptive's weights are set by hand, and a weak signal can wait until someone asks.

## Comparison 5: instructions

| | |
|---|---|
| Objective | Can a tested, automatic change to an instruction beat one written by hand? |
| Hypothesis | Automatic improvement reduces errors and causes no regressions. |
| Independent variable | The claim-checking instruction |
| Controlled | Claims, evidence, model, temperature |
| Configuration | 38 labelled claims: 12 for tuning, 10 for the promotion gate, 16 kept for the end |
| Baseline | Static instruction |
| Proposed | Automatic, promoted only after passing the gate |
| Measurements | Accuracy, false claims accepted, true claims rejected |

| Correct | Static 1.7B | Manual 1.7B | Automatic 1.7B | Static 4B | Manual 4B | Automatic 4B |
|---|---|---|---|---|---|---|
| Tuning, 12 | 11 | 8 | 12 | 11 | 12 | 12 |
| Gate, 10 | 8 | 9 | 8 | 10 | 10 | 10 |
| **Final, 16** | **16** | **13** | **16** | **16** | **16** | **16** |
| False claims accepted, of 20 | 0 | **8** | 0 | 1 | 0 | 0 |

**Interpretation.** On the final claims the automatic instruction **matched the static one and did not beat it**, because both were already perfect. Its gain was one claim in the tuning set for each model. My hand-written instruction made the small model accept 8 of 20 false claims, so an instruction that helps one model can harm another.

A deliberately damaged instruction was rejected by the gate. One candidate was tested and promoted, for 45 model calls.

**Limitations.** The final claims were too easy to separate the instructions.

## Ablation: the groundedness gate

The gate is a set of rules beside the model's verdict. It was removed with everything else unchanged, on 26 labelled claims.

| | Gate on, 4B | Gate off, 4B | Gate on, 1.7B | Gate off, 1.7B |
|---|---|---|---|---|
| Correct | 24 | **26** | 22 | **24** |
| False claims accepted, of 13 | 0 | 0 | 0 | 0 |
| True claims not accepted, of 13 | 2 | 0 | 4 | 2 |

**The hypothesis was not supported.** The models accepted no false claim without the gate, so it could only add wrong rejections. It misread careful sentences such as "does not require that … in every case" as absolute claims.

I kept the gate because it withheld real overclaims in comparison 3, and because a false rule costs a lawyer more than a held-back one. This test does not prove that choice.

## Evaluator comparison

**Method.** Four evaluators judged the same 34 frozen traces: 28 real runs and 6 altered copies, each with one hidden fault. I labelled 15 as failed. The labels were written after I had seen the official results and before any evaluator ran. **They are not independent ground truth**, and none was changed afterwards.

| | Outcome only | State rules | Model as judge | Hybrid |
|---|---|---|---|---|
| Failures caught, of 15 | 7 | 7 | 8 | 7 |
| False alarms, of 19 | **0** | 1 | 2 | 2 |
| Precision | **1.00** | 0.88 | 0.80 | 0.78 |
| Recall | 0.47 | 0.47 | 0.53 | 0.47 |
| Agreement with labels | **26 of 34** | 25 of 34 | 25 of 34 | 24 of 34 |
| Deceptive successes caught, of 7 | 0 | **6** | 4 | **6** |
| Model calls | 0 | 0 | 34 | 3 |

**Interpretation.** No evaluator was good alone, and **my hybrid had the lowest agreement**. Outcome-only and state rules make opposite mistakes. The first believes whatever the run reports. The second finds hidden faults in saved data, but passes a run that honestly reports failure, because nothing in its saved state is wrong. My hybrid does not count a reported failure as a failure. Joining those two is the obvious next step. I did not try it, because tuning on these traces would make the score meaningless.

**Disagreements worth reading**

| Trace | Truth | What happened |
|---|---|---|
| T1, says a task was created, but none exists | failed | State rules caught it. Outcome-only and the model believed the report. |
| C10, VAIDH, one reminder after a timeout | correct | The model saw a repeated event and wrongly reported a duplicate. |
| C04, baseline, reports success with an outdated date saved | failed | Outcome-only passed it. The other three caught it. |
| T6, a settlement that is in no source | failed | **All four missed it.** |

**Threats to validity.** One person wrote the labels. The baseline traces come from the initial benchmark. I designed the altered copies and the state rules, which may favour the rules.

## Automated tests

On 26 December, 234 tests passed in about 30 to 80 seconds, depending on the computer: `pytest`. On 28 December the suite had 334 passed and 1 skipped, and took longer because it includes browser tests. They cover single parts, failures, access between matters, the web API, the command line, and the whole story with a real process kill. The same suite passes in a fresh install from the submission ZIP.

These tests use offline rules in place of the models. They check the software, not the quality of the answers.

The numbers in this file were measured **before** the audit of 26 December 2026, which fixed 33 faults. They were not measured again. One real-model run on the fixed code is in [TEST_COVERAGE.md](TEST_COVERAGE.md).

## Real-model testing

All of this used both Qwen3 models on the computer described above.

| Check | Result |
|---|---|
| All five tasks in one run, `scripts/run_demo.py` | 7 of 7 checks passed in 212 s |
| Whole story, once per policy | Finished under all three, with one saved reminder each |
| Full brief | 107 to 129 s |
| Web page, desktop | 5 tabs, a question, 9 story steps, one approval, no browser errors |
| Web page, phone size | 5 tabs, no sideways scrolling |
| API | Question answered. 401 without a person, 404 for an unknown trace. |
| Command line, fresh install | Every README command ran. Exit codes 0, 1, 2 and 4 checked. |
| Reduced-budget experiment, fresh install | The same scores as the reported run |
| Common cases, fresh install | 7 of 12, with C10 timed out. Another job was using the same models. C10 alone then passed 3 of 3 in about 24 s. The other 11 results matched. |

**Faults that only real models showed,** all fixed with tests:

- The brief opened with a sentence whose logic was backwards.
- A client's date without a year was ignored.
- Recall was limited to 12 facts.
- A question about a court finding was answered from the list of saved actions.

## Limitations

- Small samples: 12 cases, two research questions, one story.
- I wrote the labels for the comparisons, and I am not a lawyer.
- The software was developed with sight of the story and the common-case pass results.
- One computer, two small models, and most conditions run once.

See [LIMITATIONS.md](LIMITATIONS.md) for the limits of the application itself.
