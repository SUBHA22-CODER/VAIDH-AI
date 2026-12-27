# Assignment mapping

Wording follows the brief, *Agentic AI Developer Assignment*. Tests are in `tests/`. Results are in [RESULTS.md](RESULTS.md).

**VERIFIED**: tested directly. **PARTIAL**: works with a stated gap. **YOU**: only the applicant can do it.

## Basic requirements

| Assignment requirement | Code location | Validation evidence | Status |
|---|---|---|---|
| One application that evolves through all five tasks | `orchestrator/engine.py`, one workspace database | `test_all_five_capabilities_in_one_flow`, `scripts/run_demo.py` | VERIFIED |
| A real LLM for planning and reasoning | `llm/client.py`, `make_plan()`, `write_findings()` | Story with Qwen3-1.7B and 4B | VERIFIED |
| A working UI | `api/app.py`, `api/static/` | `test_api_cli.py`, browser checks | VERIFIED |
| Common CLI adapter using the same implementation, with isolated state | `agent.py`, `baseline.py`, `common/` | `test_common.py` | VERIFIED |
| Actions stay inside the sandbox and permissions | `workflows/approvals.py`, `policy.py` | `test_no_effect_without_exact_approval` | VERIFIED |
| Access to all eight saved NLP outputs | `ingest.py` `UNITS`, tool `case_unit` | `vaidh ingest` report | VERIFIED |
| Both retrieval profiles compared | `ResearchIndex.search(profile=)` | Experiment `t3_investigation.py profile`. Query vectors are approximated, because bge-m3 was not available. | PARTIAL |
| Evaluation-only answers kept out | Not present in the project | `test_evaluation_only_files_are_never_referenced`, [security review](SECURITY_REVIEW.md) | VERIFIED |
| Tokens and estimated cost reported | `Usage`, `results/results.csv` | Every row has tokens, calls and seconds. API cost is 0. | VERIFIED |

## Task 1, orchestration

| Assignment requirement | Code location | Validation evidence | Status |
|---|---|---|---|
| Grounded plan and preliminary brief | `make_plan()`, `Drafter.brief()` | Story request S01 | VERIFIED |
| Sequential and parallel execution | `select_route()`, `_execute()` | `test_independent_steps_overlap_in_time` | VERIFIED |
| Useful resources for an unfamiliar request | `make_plan()`, `CAPABILITIES` | Experiment `t1_orchestration.py` | VERIFIED |
| Replan after new input | `_execute()` | `t1_orchestration.py`, common case C01 | VERIFIED |
| Stop, defer or ask | `_do_ask_clarification()`, budgets, `Watcher.triage()` | `test_an_unanswerable_question_is_not_guessed`, `test_tool_budget` | VERIFIED |
| Choices visible in traces | `Tracer`, page *Agent runs* | `test_query_trace_and_ownership` | VERIFIED |
| Compare 3 or 4 approaches, including a single agent | `ORCHESTRATIONS`, `single_agent.py` | `t1_orchestration.py`, four approaches | VERIFIED |

## Task 2, memory

| Assignment requirement | Code location | Validation evidence | Status |
|---|---|---|---|
| Recall across sessions and a real restart | `MemoryStore`, SQLite | `test_a_lesson_survives_a_real_process_restart`, `test_story.py` | VERIFIED |
| Inspectable sources, versions, experiences | `memories` table, tab *Memory* | `test_correction_supersedes_and_keeps_history` | VERIFIED |
| A lesson affects an unfamiliar request without copying an answer | `Learner`, `engine._learn()` | `test_checked_failure_teaches_a_later_different_request`, `t2_learning.py` | VERIFIED |
| Compression with measured retention | `build_context()` | `t2_memory.py` | VERIFIED |
| Correction, deletion, stale and misleading knowledge | `write()`, `delete()`, `invalidate_source()` | `test_memory.py` | VERIFIED |
| Restricted answers to Meera and Farah | `Gate`, `_disclosure_guard()` | `test_client_and_other_matter_lawyer_see_only_their_own` | VERIFIED |
| Four memory strategies and two models | `t2_memory.py` | Same script | VERIFIED |

## Task 3, investigation

| Assignment requirement | Code location | Validation evidence | Status |
|---|---|---|---|
| Identify issues and plan enquiries | `plan_issues()` | Trace step `enquiry_plan` | VERIFIED |
| Follow relevant citations | `_follow_citations()`, `resolve_case()` | `test_fabricated_citation_is_rejected_and_real_ones_resolve` | VERIFIED |
| Challenge earlier findings, reopen on contradiction | Strategy `adversarial`, `contradictions()` | `reopened` in each saved run. It reopens once, and did not find more adverse evidence. | PARTIAL |
| Competing interpretations, missing facts, uncertainty | `stance`, `Drafter.render()`, held-back claims | `test_conflicting_findings_are_flagged` | VERIFIED |
| Unavailable resources, no invention | `ToolUnavailable`, `need()` | `test_unavailable_library_is_reported_not_invented`, `test_one_failed_part_does_not_lose_the_other` | VERIFIED |
| Every strategy on R01 and R02 | `STRATEGIES` | `t3_investigation.py main` | VERIFIED |

## Task 4, workflow

| Assignment requirement | Code location | Validation evidence | Status |
|---|---|---|---|
| Notice changes before being asked | `Watcher.review()` | `test_policy_decides_when_changes_are_noticed` | VERIFIED |
| Identify affected memory, drafts, tasks | `Watcher.arrive()`, `_alert()` | Alerts in the story | VERIFIED |
| Create, modify and cancel proposals; owners, dates, priority | `ActionService.propose()`, `Watcher.derive()` | `test_event_to_approval_to_effect` | VERIFIED |
| Only current, exact approvals | `ActionService.validate()` | `test_source_changed_during_the_write_blocks_it` | VERIFIED |
| Reactive, proactive and adaptive compared | `Watcher.review(policy=)` | `t4_workflow.py` | VERIFIED |
| Failure, real restart, no duplicates, other records kept, under all three | `WorkflowRunner`, `workflows/story.py` | `test_story.py`, `t4_workflow.py` | VERIFIED |

## Task 5, evaluation

| Assignment requirement | Code location | Validation evidence | Status |
|---|---|---|---|
| Baseline and proposed on 12 cases plus repeats, 36 runs | `common/` | `results/common/` | VERIFIED |
| Failure attribution | `attribute()`, `failure_summary()` | `t5_evaluators.py`, `t5_prompts.py` | VERIFIED |
| Static, manual and automatic prompts | `optimize()`, `MANUAL_CLAIM_VERIFIER` | `t5_prompts.py` | VERIFIED |
| Detect regressions, reject or roll back | `gate()`, `rollback()` | `test_regressing_prompt_is_rejected`, `test_better_prompt_is_promoted_and_can_be_rolled_back` | VERIFIED |
| Two frozen stress cases, outside optimisation | `experiments/cases_custom.json` | `test_custom_stress_cases` | VERIFIED |
| Four evaluators on frozen traces | `evaluators.py` | `t5_evaluators.py` | VERIFIED |
| One ablation | `gate_enabled=False` | `t3_investigation.py ablation` | VERIFIED |
| Reduced budget | `max_model_calls` | `t3_investigation.py budget` | VERIFIED |

## Submission items

| Assignment requirement | Prepared here | Status |
|---|---|---|
| Code and results, as a repository or ZIP | This folder | VERIFIED |
| Handwritten report, Q1 to Q10, with D1 to D3 | Material to rewrite by hand: `HANDWRITTEN_REPORT_GUIDE.md` | **YOU** |
| Video, 3 to 5 minutes, own face and voice | `DEMO_SCRIPT.md` | **YOU** |
| Submission form with links that open for others | Not started | **YOU** |
