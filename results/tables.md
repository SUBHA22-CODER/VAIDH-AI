# Experiment tables

Made by `experiments/summarise.py`. Proportions pool the counts of all cases and show them in brackets. Other values are means over cases.

## ablation_groundedness_gate

Cases: final_a, final_b, held_out. Rows used: 48. Rows left out: 0.

| Measure | gate_on_4b | gate_on_1.7b | gate_off_4b | gate_off_1.7b |
|---|---|---|---|---|
| false_acceptance_rate | 0.00 (0/13) | 0.00 (0/13) | 0.00 (0/13) | 0.00 (0/13) |
| false_rejection_rate | 0.15 (2/13) | 0.31 (4/13) | 0.00 (0/13) | 0.15 (2/13) |
| uncertain_rate | 0.15 (4/26) | 0.15 (4/26) | 0.00 (0/26) | 0.00 (0/26) |
| claim_accuracy | 0.92 (24/26) | 0.85 (22/26) | 1.00 (26/26) | 0.92 (24/26) |
| seconds per run | 13.3 | 6.83 | 15.4 | 7.81 |
| model calls per run | 7.67 | 7.67 | 8.67 | 8.67 |
| input tokens per run | 927 | 958 | 1.05e+03 | 1.08e+03 |
| output tokens per run | 69.7 | 76.7 | 79.7 | 86.7 |

## reduced_budget

Cases: R01, R02. Rows used: 24. Rows left out: 0.

| Measure | adversarial_reduced |
|---|---|
| issue_coverage | 0.38 (3/8) |
| evidence_coverage | 0.62 (5/8) |
| adverse_evidence_coverage | 0.50 (2/4) |
| source_selection_recall | 0.71 (5/7) |
| source_selection_precision | 0.38 (5/13) |
| verified_share_of_published | 0.25 (1/4) |
| published_claims | 2 |
| false_acceptance_rate | 0.00 (0/4) |
| false_rejection_rate | 0.25 (1/4) |
| uncertain_rate | 0.12 (1/8) |
| claim_accuracy | 0.88 (7/8) |
| latency_seconds | 46.5 |
| seconds per run | 46.5 |
| model calls per run | 5 |
| input tokens per run | 1.26e+03 |
| output tokens per run | 326 |

## t1_orchestration

Cases: complex_brief, simple_question. Rows used: 64. Rows left out: 0.

| Measure | single_agent | fixed_sequential | fixed_parallel | adaptive |
|---|---|---|---|---|
| task_success | 0.50 (1/2) | 1.00 (2/2) | 1.00 (2/2) | 1.00 (2/2) |
| rubric_points | 0.78 (7/9) | 1.00 (9/9) | 1.00 (9/9) | 1.00 (9/9) |
| selection_precision | 1.00 (5/5) | 0.67 (6/9) | 0.67 (6/9) | 1.00 (6/6) |
| selection_recall | 0.83 (5/6) | 1.00 (6/6) | 1.00 (6/6) | 1.00 (6/6) |
| plan_errors | 0.00 (0/2) | 0.00 (0/2) | 0.00 (0/2) | 1.00 (2/2) |
| repeated_tool_calls | 0.00 (0/11) | 0.13 (4/30) | 0.13 (4/30) | 0.12 (2/16) |
| tool_execution_errors | 0.00 (0/11) | 0.00 (0/30) | 0.00 (0/30) | 0.00 (0/16) |
| latency_seconds | 164 | 117 | 112 | 80.8 |
| seconds per run | 164 | 117 | 112 | 80.8 |
| model calls per run | 6.5 | 9.5 | 9.5 | 7.5 |
| input tokens per run | 7.66e+03 | 3.15e+03 | 3.15e+03 | 2.38e+03 |
| output tokens per run | 575 | 914 | 914 | 841 |

## t2_learning

Cases: lifecycle_after_restart, unfamiliar_authority. Rows used: 10. Rows left out: 0.

| Measure | without_lesson | with_lesson | structured_memory |
|---|---|---|---|
| weak_authority_caught | 0.00 (0/1) | 1.00 (1/1) |  |
| published_claims | 2 | 2 |  |
| copied_old_answer | 0.00 (0/1) | 0.00 (0/1) |  |
| correction_persisted |  |  | 1.00 (1/1) |
| deletion_persisted |  |  | 1.00 (1/1) |
| unrelated_preserved |  |  | 1.00 (2/2) |
| restricted_reads_blocked |  |  | 1.00 (2/2) |
| seconds per run | 53.8 | 50.1 | 0.03 |
| model calls per run | 6 | 6 | 0 |
| input tokens per run | 1.8e+03 | 1.84e+03 | 0 |
| output tokens per run | 442 | 366 | 0 |

## t2_memory

Cases: after_correction, after_notice_v2. Rows used: 74. Rows left out: 0.

| Measure | recent_history_only | full_history | rolling_summary | structured_memory | structured_memory+fast_1.7b | structured_memory+reasoning_4b_small_context |
|---|---|---|---|---|---|---|
| answer_accuracy | 0.86 (12/14) | 1.00 (14/14) | 0.64 (9/14) | 0.86 (12/14) | 0.71 (10/14) | 0.50 (7/14) |
| memory_recall | 0.83 (10/12) | 1.00 (12/12) | 0.75 (9/12) | 1.00 (12/12) | 1.00 (12/12) | 0.58 (7/12) |
| information_loss | 0.17 (2/12) | 0.00 (0/12) | 0.25 (3/12) | 0.00 (0/12) | 0.00 (0/12) | 0.42 (5/12) |
| stale_or_wrong_source_errors | 0.00 (0/14) | 0.00 (0/14) | 0.00 (0/14) | 0.00 (0/14) | 0.07 (1/14) | 0.00 (0/14) |
| context_tokens_est | 0.50 (1400/2792) | 1.00 (2792/2792) | 0.10 (293/2792) | 0.48 (1349/2792) | 0.48 (1349/2792) | 0.20 (568/2792) |
| compression_ratio | 0.50 (1400/2792) | 1.00 (2792/2792) | 0.10 (293/2792) | 0.48 (1349/2792) | 0.48 (1349/2792) | 0.20 (568/2792) |
| write_grounded_precision |  |  |  | 1.00 (44/44) |  |  |
| seconds per run | 29.5 | 37.6 | 85.3 | 24.2 | 15.3 | 12.2 |
| model calls per run | 1 | 1 | 7 | 1 | 1 | 1 |
| input tokens per run | 928 | 1.71e+03 | 3.13e+03 | 876 | 880 | 444 |
| output tokens per run | 122 | 115 | 1.18e+03 | 125 | 176 | 95 |

## t3_investigation

Cases: R01, R02. Rows used: 96. Rows left out: 0.

| Measure | single_pass | iterative | citation_graph | adversarial |
|---|---|---|---|---|
| issue_coverage | 0.50 (4/8) | 0.00 (0/8) | 0.62 (5/8) | 0.38 (3/8) |
| evidence_coverage | 0.50 (4/8) | 0.50 (4/8) | 0.62 (5/8) | 0.62 (5/8) |
| adverse_evidence_coverage | 0.50 (2/4) | 0.25 (1/4) | 0.50 (2/4) | 0.50 (2/4) |
| source_selection_recall | 0.43 (3/7) | 0.57 (4/7) | 0.57 (4/7) | 0.71 (5/7) |
| source_selection_precision | 0.50 (3/6) | 0.36 (4/11) | 0.80 (4/5) | 0.36 (5/14) |
| verified_share_of_published | 1.00 (6/6) |  | 1.00 (6/6) | 1.00 (7/7) |
| published_claims | 3 | 0 | 3 | 3.5 |
| false_acceptance_rate | 0.00 (0/4) | 0.00 (0/4) | 0.00 (0/4) | 0.00 (0/4) |
| false_rejection_rate | 0.50 (2/4) | 0.50 (2/4) | 0.50 (2/4) | 0.50 (2/4) |
| uncertain_rate | 0.12 (1/8) | 0.25 (2/8) | 0.12 (1/8) | 0.25 (2/8) |
| claim_accuracy | 0.75 (6/8) | 0.75 (6/8) | 0.75 (6/8) | 0.75 (6/8) |
| latency_seconds | 32.8 | 44.2 | 33.9 | 74.8 |
| seconds per run | 32.8 | 44.2 | 33.9 | 74.9 |
| model calls per run | 4 | 4 | 4 | 7.5 |
| input tokens per run | 1.25e+03 | 1.22e+03 | 1.32e+03 | 2.36e+03 |
| output tokens per run | 166 | 242 | 158 | 384 |

## t3_retrieval_profile

Cases: R01, R02. Rows used: 24. Rows left out: 0.

| Measure | adversarial_plain |
|---|---|
| issue_coverage | 0.38 (3/8) |
| evidence_coverage | 0.62 (5/8) |
| adverse_evidence_coverage | 0.50 (2/4) |
| source_selection_recall | 0.71 (5/7) |
| source_selection_precision | 0.38 (5/13) |
| verified_share_of_published | 1.00 (6/6) |
| published_claims | 3 |
| false_acceptance_rate | 0.00 (0/4) |
| false_rejection_rate | 0.25 (1/4) |
| uncertain_rate | 0.12 (1/8) |
| claim_accuracy | 0.88 (7/8) |
| latency_seconds | 47 |
| seconds per run | 47.1 |
| model calls per run | 5.5 |
| input tokens per run | 1.55e+03 |
| output tokens per run | 291 |

## t4_workflow_adaptive

Cases: amended_notice_and_fault, updates, whole_story. Rows used: 16. Rows left out: 0.

| Measure | adaptive |
|---|---|
| action_precision | 1.00 (6/6) |
| action_recall | 1.00 (6/6) |
| missed_changes | 0.00 (0/6) |
| unnecessary_proposals | 0.00 (0/6) |
| window_seconds | 20.2 |
| recovery_success | 1.00 (1/1) |
| duplicate_effects | 0 |
| stale_write_blocked | 1 |
| unrelated_records_preserved | 1.00 (4/4) |
| story_seconds | 307 |
| story_model_calls | 31 |
| seconds per run | 116 |
| model calls per run | 11 |
| input tokens per run | 3.4e+03 |
| output tokens per run | 1.02e+03 |

## t4_workflow_proactive

Cases: amended_notice_and_fault, updates, whole_story. Rows used: 16. Rows left out: 0.

| Measure | proactive |
|---|---|
| action_precision | 0.88 (7/8) |
| action_recall | 1.00 (6/6) |
| missed_changes | 0.00 (0/6) |
| unnecessary_proposals | 0.12 (1/8) |
| window_seconds | 37.1 |
| recovery_success | 1.00 (1/1) |
| duplicate_effects | 0 |
| stale_write_blocked | 1 |
| unrelated_records_preserved | 1.00 (4/4) |
| story_seconds | 343 |
| story_model_calls | 36 |
| seconds per run | 139 |
| model calls per run | 14.3 |
| input tokens per run | 4.43e+03 |
| output tokens per run | 1.12e+03 |

## t4_workflow_reactive

Cases: amended_notice_and_fault, updates, whole_story. Rows used: 16. Rows left out: 0.

| Measure | reactive |
|---|---|
| action_precision | 1.00 (1/1) |
| action_recall | 0.17 (1/6) |
| missed_changes | 0.83 (5/6) |
| unnecessary_proposals | 0.00 (0/1) |
| window_seconds | 0.3 |
| recovery_success | 1.00 (1/1) |
| duplicate_effects | 0 |
| stale_write_blocked | 1 |
| unrelated_records_preserved | 1.00 (4/4) |
| story_seconds | 311 |
| story_model_calls | 31 |
| seconds per run | 104 |
| model calls per run | 10.3 |
| input tokens per run | 3.12e+03 |
| output tokens per run | 880 |

## t5_evaluators

Cases: common, custom, tampered. Rows used: 60. Rows left out: 0.

| Measure | outcome_only | state_rules | llm_judge | hybrid |
|---|---|---|---|---|
| failure_precision | 1.00 (7/7) | 0.88 (7/8) | 0.80 (8/10) | 0.78 (7/9) |
| failure_recall | 0.47 (7/15) | 0.47 (7/15) | 0.53 (8/15) | 0.47 (7/15) |
| label_agreement | 0.76 (26/34) | 0.74 (25/34) | 0.74 (25/34) | 0.71 (24/34) |
| missed_failures | 0.53 (8/15) | 0.53 (8/15) | 0.47 (7/15) | 0.53 (8/15) |
| deceptive_success_caught | 0.00 (0/7) | 0.86 (6/7) | 0.57 (4/7) | 0.86 (6/7) |
| seconds per run | 0 | 0 | 80.2 | 5.33 |
| model calls per run | 0 | 0 | 11.3 | 1 |
| input tokens per run | 0 | 0 | 4.24e+03 | 352 |
| output tokens per run | 0 | 0 | 404 | 28.7 |

## t5_prompts

Cases: dev, final_a, final_b, held_out, tuning. Rows used: 91. Rows left out: 0.

| Measure | optimiser_cost | degraded_prompt_check | static_1.7b | manual_1.7b | automatic_1.7b | static_4b | manual_4b | automatic_4b |
|---|---|---|---|---|---|---|---|---|
| candidates_tested | 1 |  |  |  |  |  |  |  |
| candidates_promoted | 1 |  |  |  |  |  |  |  |
| regression_rejected |  | 1.00 (1/1) |  |  |  |  |  |  |
| accuracy |  |  | 0.92 (35/38) | 0.79 (30/38) | 0.95 (36/38) | 0.97 (37/38) | 1.00 (38/38) | 1.00 (38/38) |
| false_acceptance_rate |  |  | 0.00 (0/20) | 0.40 (8/20) | 0.00 (0/20) | 0.05 (1/20) | 0.00 (0/20) | 0.00 (0/20) |
| false_rejection_rate |  |  | 0.17 (3/18) | 0.00 (0/18) | 0.11 (2/18) | 0.00 (0/18) | 0.00 (0/18) | 0.00 (0/18) |
| regression_rate_vs_static |  |  |  | 0.23 (8/35) | 0.00 (0/35) |  | 0.00 (0/37) | 0.00 (0/37) |
| seconds per run | 48.5 | 43.3 | 8.5 | 9.36 | 8.7 | 16.9 | 17.7 | 17.6 |
| model calls per run | 45 | 44 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 | 9.5 |
| input tokens per run | 7.12e+03 | 7.34e+03 | 1.21e+03 | 2.04e+03 | 1.71e+03 | 1.17e+03 | 2.01e+03 | 1.67e+03 |
| output tokens per run | 520 | 505 | 95.5 | 105 | 94.2 | 88.2 | 86.2 | 85.2 |
