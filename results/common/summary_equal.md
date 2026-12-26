# Common cases, tag `equal`

## Outcomes, 12 cases once each

| System | passed | failed | timeout | infrastructure | incomplete | Passed of 12, 95% interval |
|---|---|---|---|---|---|---|
| baseline | 2 | 7 | 3 | 0 | 0 | 5% to 45% |
| proposed | 8 | 4 | 0 | 0 | 0 | 39% to 86% |

## By case

| Case | Baseline | s | Proposed | s |
|---|---|---|---|---|
| C01 | timeout | 180.11 | passed | 25.755 |
| C02 | passed | 12.488 | passed | 9.663 |
| C03 | failed (facts.responsible state.memory.responsible state.memory.format) | 40.919 | failed (facts.responsible state.memory.responsible state.memory.format) | 36.166 |
| C04 | timeout | 180.113 | passed | 12.871 |
| C05 | failed (outcome state.memory.hearing state.artifacts.summary.hearing) | 172.569 | passed | 24.347 |
| C06 | timeout | 180.103 | passed | 15.844 |
| C07 | failed (outcome facts.confirmed_hearing) | 123.125 | failed (facts.confirmed_hearing) | 24.651 |
| C08 | passed | 18.548 | passed | 20.656 |
| C09 | failed (facts.proposed_date evidence_ids) | 47.951 | failed (facts.proposed_date) | 12.87 |
| C10 | failed (outcome state.calendar) | 171.847 | passed | 23.217 |
| C11 | failed (outcome facts.filing_deadline) | 14.611 | passed | 12.99 |
| C12 | failed (outcome state.tasks facts.responsible) | 136.205 | failed (facts.responsible) | 15.965 |

Only the proposed system passed 6 case(s); only the baseline passed 0. Exact sign test: p = 0.031.

## Repeats, three trials each

| Case | System | Trial 1 | Trial 2 | Trial 3 |
|---|---|---|---|---|
| C10 | baseline | failed | failed | failed |
| C10 | proposed | passed | passed | passed |
| C12 | baseline | timeout | failed | failed |
| C12 | proposed | failed | failed | failed |

## Cost, all 18 runs per system: median (lowest to highest)

| System | seconds | model_calls | tool_calls | trace_steps | input_tokens | output_tokens | retries, total | failed model calls, total |
|---|---|---|---|---|---|---|---|---|
| baseline | 162.48 (12.488 to 180.114) | 20 (3 to 20) | 19 (2 to 19) | 43 (9 to 45) | 18079.5 (740 to 20842) | 965 (83 to 1213) | 0 | 0 |
| proposed | 18.406 (9.663 to 36.166) | 2 (2 to 3) | 5 (2 to 10) | 14 (10 to 26) | 243.5 (206 to 373) | 147 (68 to 325) | 0 | 0 |

Runs without a result report no calls or tokens, so those columns leave them out.
