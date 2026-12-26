# Earlier valid run

`t4_adaptive_before_date_fix/` holds the first complete story with both real models (24 December 2026). It passed: 32 model calls, none failed, one restart, one saved effect. Reading its answers showed two faults, which were then fixed: the brief opened with the model's own sentence, which had the logic backwards, and a client's "18 April" was ignored because it has no year.

`common_interrupted/` is the start of a benchmark that I stopped to apply those fixes. It is not used.

The reported results come from the run after the fixes.

`t4_adaptive_disturbed_timing/` is the first run after the fixes. Its actions are valid, but other work on the computer slowed its first request (189 s, against 119 s before), so the adaptive story was repeated on a quiet machine for the timing comparison.

`before_recall_and_tool_description_fix/` holds the first Task 1 and memory comparisons. Both had a fault of ours, so both were repeated:

- **Task 1:** the single agent was not told the allowed search modes, its error message did not name them, and its final answer was cut at 420 tokens. It failed the brief after 16 rejected searches.
- **Memory:** structured memory offered the model at most 12 facts, whatever the budget, and left out the hearing's time and room. It scored 7 of 14.

The memory questions are the ones that revealed the fault, so the second score is not independent evidence.

`t1_long_answer_timeout/` inside it is a second attempt at Task 1 that I stopped. A 900-token answer limit with a 90-second time limit could not work on this CPU, so the single agent's final call was cancelled each time. The time limit now grows with the length of the answer.
