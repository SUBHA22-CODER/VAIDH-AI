# Frontend bug report

18 defects. All fixed. Tests are in `tests/e2e/test_site.py` unless another file is named.

"Original" means the defect was in the page before the redesign. "Redesign" means the redesign introduced it and testing caught it.

| ID | From | Problem | Cause | Test |
|---|---|---|---|---|
| F01 | Original | Back did not return to the last page | Tabs replaced the history entry | `test_back_button_returns_to_the_last_page` |
| F02 | Original | Reload lost the open answer | Answers had no address | `test_research_shows_exact_words_beside_each_finding` |
| F03 | Original | An empty question did nothing | No message | `test_empty_question_is_explained` |
| F04 | Original | With a real model the main brief stopped at 20 calls and read as "not enough evidence", though 5 claims had passed | The page never sent a limit or explained the stop | `test_model_call_limit_is_sent` |
| F05 | Original | If the server was down at the start the page stayed blank | The first request had no error path | `test_server_down_at_the_start_is_reported` |
| F06 | Redesign | "Working" was dark text on dark green | Hover colour beat the disabled colour | `test_disabled_button_stays_readable` |
| F07 | Redesign | A plain request was labelled "Tested proposition" | Every research question was treated as a proposition | `test_plain_request_is_not_called_a_proposition` |
| F08 | Original | The health check was slow when both model servers were down | They were asked one after the other | `tests/failure/test_health.py` |
| F09 | Redesign | A damaged link left an empty page | `decodeURIComponent` threw | `test_damaged_link_is_explained` |
| F10 | Redesign | Status said "rules stand in" when they would not | The provider setting was ignored | `test_model_status_says_what_will_happen` |
| F11 | Redesign | The page jumped while loading. Layout shift reached 0.94 | Headings and footer were drawn before their data | `test_page_does_not_jump_while_it_loads` |
| F12 | Original | Reload during a run called it "Interrupted". The first fix then stopped at once | The person was compared before being recorded | `test_reload_during_a_run_goes_back_to_it` |
| F13 | Redesign | An investigation did not say what it found | Only a stop reason came before the findings | `test_investigation_opens_with_what_was_found` |
| F14 | Redesign | The masthead covered the answer heading | Scroll offset too small | `test_headings_are_not_hidden_by_the_masthead` |
| F15 | Redesign | A cut-short timeline event gave advice that could not work | One message for two places | `test_a_timeline_run_that_was_cut_short_gives_advice_that_works` |
| F16 | Redesign | Tablet text over the photograph had 2.0:1 contrast | The shade faded out where text still ran | `test_photograph_is_dark_behind_text_that_crosses_it` |
| F17 | Original | Research answers showed raw `[verified, supports]` lines | The pattern matched only `[verified]` | `test_investigation_opens_with_what_was_found` |
| F18 | Original | A rule-written answer showed the storage name `coastal:invoice_amount` | The page printed the stored key | `test_short_answer_has_no_storage_names` |

Also fixed: a missing favicon gave a 404 on every visit. `tests/integration/test_api_cli.py` now checks it.

axe also found an unnamed status link, an invalid list and 12 scroll areas the keyboard could not reach. All are fixed. axe is not part of the test suite.

## Open, not fixed

- Timeline events still use the server's limit of 20 model calls. With Gemini the first event was cut short. Set `VAIDH_MAX_MODEL_CALLS` to raise it.
