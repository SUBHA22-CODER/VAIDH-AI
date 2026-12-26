# Common cases, tag `names`

## Outcomes, 12 cases once each

| System | passed | failed | timeout | infrastructure | incomplete | Passed of 12, 95% interval |
|---|---|---|---|---|---|---|
| baseline | 2 | 3 | 7 | 0 | 0 | 5% to 45% |
| proposed | 11 | 1 | 0 | 0 | 0 | 65% to 99% |

## By case

| Case | Baseline | s | Proposed | s |
|---|---|---|---|---|
| C01 | timeout | 180.105 | passed | 40.914 |
| C02 | passed | 16.451 | passed | 15.712 |
| C03 | failed (state.memory.responsible state.memory.format) | 46.987 | passed | 59.541 |
| C04 | failed (state.memory.hearing) | 46.328 | passed | 21.352 |
| C05 | timeout | 180.106 | passed | 30.714 |
| C06 | timeout | 180.108 | passed | 24.438 |
| C07 | timeout | 180.111 | passed | 38.891 |
| C08 | passed | 23.782 | passed | 32.644 |
| C09 | timeout | 180.107 | failed (facts.proposed_date) | 19.309 |
| C10 | timeout | 180.12 | passed | 39.75 |
| C11 | failed (outcome facts.filing_deadline) | 21.478 | passed | 16.75 |
| C12 | timeout | 180.11 | passed | 24.081 |

Only the proposed system passed 9 case(s); only the baseline passed 0. Exact sign test: p = 0.004.

## Repeats, three trials each

| Case | System | Trial 1 | Trial 2 | Trial 3 |
|---|---|---|---|---|
| C10 | baseline | timeout | timeout | timeout |
| C10 | proposed | passed | passed | passed |
| C12 | baseline | timeout | timeout | timeout |
| C12 | proposed | passed | passed | passed |

## Cost, all 18 runs per system: median (lowest to highest)

| System | seconds | model_calls | tool_calls | trace_steps | input_tokens | output_tokens | retries, total | failed model calls, total |
|---|---|---|---|---|---|---|---|---|
| baseline | 180.109 (16.451 to 180.12) | 5 (3 to 9) | 4 (2 to 8) | 15 (9 to 25) | 1851 (740 to 3830) | 143 (83 to 279) | 0 | 0 |
| proposed | 27.576 (15.712 to 59.541) | 2 (2 to 3) | 5 (2 to 10) | 14 (10 to 26) | 243.5 (206 to 373) | 132 (68 to 321) | 0 | 0 |

Runs without a result report no calls or tokens, so those columns leave them out.
