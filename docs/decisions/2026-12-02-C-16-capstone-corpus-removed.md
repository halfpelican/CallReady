# C-16: the capstone corpus and its k6 load tests leave the working tree

Date: 2026-12-02
Decided by: Benjamin
Status: Settled
Affects: `backend/corpus/`, `backend/tests/load/`, thirteen scripts in `backend/scripts/`, `backend/apps/accounts/management/`, seven test files removed, seven edited and six more corrected in comments and docstrings only, a new test helper module, six kept scripts (`measurement_record.py` and `citation_harness.py` in code and text, `check_flm.py`, `thread_set.py`, `question_set.py` and `snapshot_measurement_db.py` in text only), comments and docstrings in five application modules, the root `.gitignore`, `backend/apps/core/constants.py` (its docstring), `backend/CLAUDE.md` section 5, `backend/README.md`, `backend/docs/measurement-runbook.md`, `backend/docs/alpha-deployment.md`, `backend/docs/ai-provider.md`, `backend/docs/schema-v1.md`, the root `README.md`, `docs/SPEC.md` (CR-13), `docs/BACKLOG.md` (S2-6b, S2-7); dated pointers in C-01, C-10 and C-11

## Decision

On 2 December 2026 Benjamin ruled that `backend/corpus/` and `backend/tests/load/` are removed, with the scripts and the management command that only serve them and the tests of those (ticket S2-6b, CR-13). Git history keeps every file. A test of a property CallReady still needs is kept and re-pointed at synthetic inputs, or dropped only where another kept test already holds the property.

He set four conditions for this ticket, each met as described below:

1. No dropped test is an RBAC, permission-scoped retrieval or dual-role test.
2. The dual-role coverage figure is recorded before and after, and does not fall.
3. This note lists each script that stays and the kept code that imports it, and says why the test count differs between this machine and CI.
4. For each dropped test of a property CallReady still needs, this note names the kept test that holds that property, by file and test name.

Two more things held throughout. They are standing rules of the project, not conditions he set for this ticket, and the clause he approved for S2-7 has the audit check the first of them:

- **C-10's database guards.** The guard (`refuse_protected_database` and `PROTECTED_REASONS` in `backend/scripts/measurement_record.py`, refusing `kmp` and `callready`), its own tests and the tests of every caller that stays are kept. Two tests of a removed caller went with it.
- **`main` stays green.** No migration is edited or added, the literal `outbox/` line in `backend/.gitignore` is not touched, and nothing under `backend/frontend/`, `android/` or `demo-data/` is edited.

## Why

C-11 removed the capstone's measurement outputs and kept the inputs, the load tests and every script, because tests read them. CallReady measures nothing against the capstone's objectives, its demonstration data is `demo-data/` (CR-13, S2-6), and the public repository should not carry a corpus written for another product. What the kept tests needed from the corpus was a few inputs of a known shape, and synthetic inputs give them that.

## What went

Paths are from the repository root. Counts are tracked files: 117 in all.

| Path | Files | What it was |
|---|---|---|
| `backend/corpus/` | 88 | The capstone's inputs: `demo/` 2, `objective-02/` 41, `objective-04/` 17, `objective-05/` 22, `objective-06/` 6. Documents, transcripts, manifests, the thirty-question set and the thread set, references, a roster, and the development sets the tuned constants were chosen on |
| `backend/tests/load/` | 6 | `README.md`, `common.js`, `nfr08_query_p90.js`, `nfr09_concurrency.js`, `run.ps1`, `results/.gitkeep`: the k6 load tests of NFR-08 and NFR-09. `backend/tests/` held nothing else and is gone |
| `backend/apps/accounts/management/` | 3 | `commands/create_load_test_users.py` and the two `__init__.py`: the load tests' accounts (D-82 rule 6), the package's only command. The package is gone |
| `backend/scripts/` | 13 | The scripts below |
| Test files | 7 | `backend/apps/documents/tests/test_objective05_verify.py`, `backend/apps/documents/tests/test_seed_objective02_tags.py`, `backend/apps/meetings/tests/test_objective04_scripts.py`, `backend/apps/accounts/tests/test_create_load_test_users.py`, `backend/apps/api/tests/test_load_test_timeout_agreement.py`, `backend/apps/api/tests/test_nfr08_k6_scoring.py`, `backend/apps/ai/tests/test_server_record_preflight.py` |

The thirteen scripts, each as its own docstring describes it:

| Script | What it did |
|---|---|
| `ingest_objective02.py` | Ingested the Objective 02 corpus through the running API and recorded what happened |
| `conversation_http_check.py` | FR-13 through the server: checked that the history a turn reads from QueryLog is wired (D-86 decision 6) |
| `seed_objective02_tags.py` | Tagged the Objective 02 documents from the manifest (D-74) and marked grown the values only restricted material carries |
| `seed_objective06_queries.py` | Seeded Objective 06's thirty queries through the pipeline |
| `classification_dev_sweep.py` | Chose `CLASSIFICATION_CONFIDENCE_THRESHOLD` on the development documents (D-106) |
| `objective05_verify.py` | Scored Objective 05: the twenty classified documents against the frozen reference set |
| `objective04_run.py` | Ran one Objective 04 set through FR-09 and FR-16 and recorded what was stored (D-125) |
| `objective04_verify.py` | Scored Objective 04 from a person's adjudication sheet |
| `objective06_verify.py` | Scored Objective 06: the seeded thirty against the gap log |
| `knowledge_map_reach.py` | Measured how far a knowledge-map walk reaches on the reference corpus, behind FR-20's two caps (D-132) |
| `exclusion_dev_check.py` | D-108's development check of the knowledge-gap permission exclusion |
| `grouping_dev_sweep.py` | Chose `GAP_GROUPING_THRESHOLD` on the development paraphrase set (D-109) |
| `server_record.py` | Which HTTP server a measurement went through (D-85, D-87), and `run.ps1`'s pre-flight and finalise steps |

Its eight-line `in_process()` was not lost: it moved unchanged into `measurement_record.py`, and `citation_harness.py` now calls it there. Apart from that call, the harness lost its import of `server_record`, and three passages of its docstring and one comment were corrected (listed under "The scripts that stay"); nothing else in it changed.

## Every test removed, re-pointed, edited or added

### Removed: 179 test cases

Collected with `pytest --collect-only -q` on their node ids at `08e8552`, before anything was deleted: 179.

| File | Cases | Why it went |
|---|---|---|
| `backend/apps/ai/tests/test_server_record_preflight.py` | 79 | Every test is of `server_record.py`, removed |
| `backend/apps/ai/tests/test_fr13_measurement_scripts.py`, in part | 35 | The frozen thread set's own properties (7 tests, 7 cases), `server_record.py` (6 tests, 13 cases), `conversation_http_check.py` (12 tests, 13 cases), `ingest_objective02.py` (2) |
| `backend/apps/meetings/tests/test_objective04_scripts.py` | 22 | Every test is of `objective04_verify.py` or `objective04_run.py`, removed |
| `backend/apps/accounts/tests/test_create_load_test_users.py` | 14 | Every test is of `create_load_test_users`, removed |
| `backend/apps/documents/tests/test_objective05_verify.py` | 10 | Every test scores with `objective05_verify.py`, removed, against `corpus/objective-05/reference.json` |
| `backend/apps/ai/tests/test_measurement_scripts.py`, in part | 9 | The frozen thirty-question set's own properties (5) and `ingest_objective02.py` (4) |
| `backend/apps/api/tests/test_nfr08_k6_scoring.py` | 3 | Runs `tests/load/nfr08_query_p90.js` under k6, removed |
| `backend/apps/documents/tests/test_seed_objective02_tags.py` | 2 | Both run `seed_objective02_tags.py`, removed |
| `backend/apps/api/tests/test_load_test_timeout_agreement.py` | 2 | Both read `tests/load/common.js`, removed |
| `backend/apps/api/tests/test_request_body_bound.py`, in part | 2 | One reads `ingest_objective02.py`'s oversize margin, one `server_record.py`'s copy of the ceiling |
| `backend/apps/documents/tests/test_classification_scheme.py`, in part | 1 | Runs `seed_objective02_tags.py --scheme-only`, removed |

The removed tests, by name, with the number of cases where a test is parametrized:

- `backend/apps/documents/tests/test_objective05_verify.py` (10): `test_a_topic_proposal_is_what_clause_3_asks_for`, `test_a_project_or_process_value_outside_the_scheme_is_discarded_and_meets_clause_3` (4), `test_a_project_or_process_proposal_is_a_clause_3_violation` (2), `test_an_ai_link_to_a_value_the_classifier_created_is_a_clause_3_violation`, `test_a_topic_longer_than_a_tag_name_is_discarded_and_reported_as_a_clause_3_violation`, `test_clause_2_judges_a_haiku_department_by_its_own_threshold_and_the_type_by_the_shared_one`.
- `backend/apps/documents/tests/test_seed_objective02_tags.py` (2): `test_the_linked_mode_marks_grown_the_values_only_restricted_material_carries`, `test_the_scheme_only_mode_marks_nothing`.
- `backend/apps/accounts/tests/test_create_load_test_users.py` (14): `test_it_creates_numbered_employees_who_sign_in_with_the_environments_password`, `test_it_runs_without_the_flag_when_debug_is_on`, `test_a_second_run_creates_nothing_new_and_resets_each_password_to_the_environments`, `test_a_larger_count_adds_only_the_missing_accounts`, `test_it_refuses_without_load_test_password`, `test_it_refuses_an_empty_load_test_password`, `test_it_refuses_a_password_that_fails_fr_01s_rules_and_never_echoes_it` (4), `test_it_refuses_to_run_with_debug_off_unless_told_the_database_is_local`, `test_it_refuses_an_existing_account_that_is_not_an_employee`, `test_the_count_is_one_to_ninety_nine` (2).
- `backend/apps/ai/tests/test_fr13_measurement_scripts.py` (35): `test_the_http_check_refuses_a_server_on_another_database`, `test_the_verdict_comes_from_the_rows_the_server_wrote` (2), `test_the_thread_set_validates`, `test_the_thread_set_has_d86s_composition`, `test_every_follow_up_but_the_topic_change_is_spelled_out_differently`, `test_every_phrase_is_in_its_source_and_every_source_has_a_phrase`, `test_no_administrator_only_phrase_is_in_anything_an_employee_can_read`, `test_the_reviewers_page_carries_every_question_of_the_json`, `test_the_http_check_threads_are_frozen_with_the_set`, `test_the_command_line_says_the_server_and_its_threads` (6), `test_d85s_server_has_no_problem`, `test_another_server_contradicts_d85` (3), `test_a_failed_lookup_is_a_warning_not_a_contradiction`, `test_process_0_is_never_recorded_as_the_listening_process`, `test_a_real_listening_process_is_recorded_as_before`, `test_the_http_check_refuses_without_a_dump_hash`, `test_the_http_check_refuses_kmp_even_unrecorded`, `test_the_http_check_refuses_callready_even_unrecorded`, `test_the_http_check_refuses_without_the_accounts`, `test_the_http_check_refuses_when_flm_is_not_there`, `test_the_http_check_refuses_a_server_that_is_not_d85s`, `test_the_verdicts`, `test_the_pacer_keeps_asks_apart_start_to_start`, `test_a_reply_naming_an_out_of_scope_source_is_a_leak`, `test_the_server_database_check`, `test_the_ingestion_results_carry_the_server`, `test_the_ingestion_refuses_another_server_before_signing_in`.
- `backend/apps/documents/tests/test_classification_scheme.py` (1): `test_the_objective_05_scheme_only_seed_puts_all_its_topics_in_the_scheme`.
- `backend/apps/meetings/tests/test_objective04_scripts.py` (22): `test_the_proposed_pairing_follows_shared_words_and_proposes_each_reference_item_once`, `test_the_sheet_has_one_row_per_extracted_item_and_leaves_the_decision_blank`, `test_recall_is_matched_reference_items_over_all_reference_items_and_eighty_percent_meets_it`, `test_seven_of_ten_is_below_the_floor`, `test_extras_are_unmatched_extracted_items_over_all_extracted_items_and_ten_percent_meets_it`, `test_two_extras_in_ten_extracted_is_over_the_ceiling`, `test_the_numbers_are_pooled_over_transcripts_not_averaged`, `test_a_named_owner_given_to_the_reference_user_passes`, `test_a_named_owner_stored_as_unassigned_passes_even_where_the_reference_names_a_user`, `test_a_named_owner_given_to_a_different_user_fails_the_objective`, `test_a_named_owner_given_to_a_user_where_the_reference_says_unassigned_fails`, `test_an_item_with_no_named_owner_is_not_an_attribution_at_all`, `test_an_extra_item_given_to_a_user_needs_the_persons_verdict_on_its_owner`, `test_a_blank_decision_is_refused`, `test_a_reference_item_claimed_twice_is_refused_so_a_duplicate_is_an_extra_by_decision`, `test_an_unknown_ref_and_another_transcripts_ref_are_refused`, `test_a_sheet_whose_rows_are_not_the_runs_items_is_refused`, `test_a_transcript_without_a_ready_summary_means_the_objective_is_not_met`, `test_a_meeting_that_raised_no_action_items_scores_cleanly_when_none_are_extracted`, `test_due_dates_are_compared_only_where_the_reference_gives_one_and_never_change_the_verdict`, `test_the_write_up_states_each_bar_its_result_and_the_spend`, `test_cost_is_tokens_at_the_stated_prices_and_absent_for_a_model_with_none`.
- `backend/apps/api/tests/test_load_test_timeout_agreement.py` (2): `test_the_k6_copy_of_the_slot_timeout_equals_the_servers`, `test_the_k6_ask_timeout_is_the_slot_timeout_plus_a_margin`.
- `backend/apps/api/tests/test_nfr08_k6_scoring.py` (3): `test_a_run_with_every_ask_answered_has_a_p90_in_milliseconds`, `test_a_503_is_a_result_counted_as_a_miss_slower_than_any_answer`, `test_any_other_status_is_a_harness_failure_and_the_run_is_invalid`.
- `backend/apps/ai/tests/test_server_record_preflight.py` (79): `test_a_second_threads_option_wins_as_getopt_reads_it`, `test_the_venv_and_its_waitress_are_read_from_the_command_line`, `test_debug_is_read_from_the_unmatched_api_path` (5), `test_no_reply_is_unknown_not_off`, `test_debug_on_contradicts_d85_and_unknown_only_warns`, `test_the_log_formats_waitress_lines_are_read_in`, `test_the_previous_run_ends_at_its_latest_evidence`, `test_d85s_server_restarted_since_the_last_run_is_ready`, `test_the_preflight_refuses_what_is_not_d85s` (6), `test_a_missing_threads_option_is_refused_as_4_not_as_unknown`, `test_a_server_not_restarted_since_the_last_run_is_refused`, `test_a_log_from_before_the_listening_process_is_not_its_log`, `test_a_log_that_cannot_give_the_start_is_refused` (3), `test_only_the_windows_queue_lines_are_copied`, `test_none_in_the_window_is_recorded_as_none`, `test_a_restart_inside_the_window_makes_the_run_invalid`, `test_another_process_at_the_end_makes_the_run_invalid`, `test_a_summary_from_another_run_is_left_alone`, `test_netstat_names_the_pid_listening_on_the_port_and_no_other`, `test_netstat_gives_every_listening_pid_or_says_why_not` (4), `test_netstat_that_exits_non_zero_is_unread`, `test_the_ports_own_rows_give_every_live_owner` (7), `test_a_rows_query_that_exits_non_zero_is_unread`, `test_one_process_is_taken_only_when_it_alone_holds_the_port` (10), `test_nothing_is_taken_when_either_source_could_not_be_read`, `test_a_listen_row_is_taken_when_no_other_process_is_seen_on_the_port` (3), `test_a_listen_row_is_not_taken_when_a_source_cannot_be_read` (3), `test_a_readable_listen_row_is_not_taken_while_the_ports_rows_show_another_owner`, `test_a_readable_listen_row_is_not_taken_while_netstat_lists_another_listener`, `test_a_second_listener_that_goes_away_lets_the_listen_row_be_taken`, `test_a_listener_with_no_listen_row_is_found_when_netstat_and_its_row_agree`, `test_when_netstat_misreports_too_the_ports_own_row_names_the_process`, `test_a_second_process_on_the_port_that_nobody_can_read_is_not_passed_over`, `test_two_readable_listeners_are_never_reported_as_nothing_listening`, `test_the_lookup_is_tried_again_before_it_says_nothing_is_listening`, `test_nothing_listening_is_said_only_after_the_wait_and_in_the_same_words`, `test_a_listen_row_and_a_netstat_line_naming_process_0_do_not_end_the_search`, `test_only_rows_naming_process_0_are_reported_as_the_listen_row_reports_them`, `test_a_process_nobody_can_read_is_returned_after_the_wait_with_a_note_that_says_so`, `test_a_lookup_that_could_not_be_read_never_says_nothing_is_listening` (2), `test_off_windows_the_process_is_not_looked_up_and_nothing_waits`, `test_the_record_says_which_lookup_found_the_process`, `test_the_closing_check_says_how_it_found_the_process`, `test_another_process_found_by_a_fallback_still_makes_the_run_invalid`, `test_no_process_found_at_the_end_still_makes_the_run_invalid`.
- `backend/apps/ai/tests/test_measurement_scripts.py` (9): `test_the_thirty_question_set_validates`, `test_the_thirty_question_set_has_d84s_proportions`, `test_every_scoped_question_expects_the_answer_for_the_administrator_and_none_for_the_employee`, `test_the_sources_are_the_manifest_and_cover_it`, `test_a_full_ingestion_refuses_a_folder_that_holds_results`, `test_the_default_folder_is_refused_because_it_holds_the_6_october_results`, `test_results_go_to_the_output_folder_with_the_record`, `test_an_unread_chunk_count_is_a_miss_not_a_pass`, `test_the_frozen_set_gives_every_answerable_question_its_alternatives_and_validates`.
- `backend/apps/api/tests/test_request_body_bound.py` (2): `test_objective_02s_oversized_item_still_reaches_the_view`, `test_the_measurement_scripts_tell_the_server_to_start_with_the_ceiling`.

### Re-pointed at synthetic inputs: 47 test cases

The count of each is unchanged. The thread set and its manifest are a new helper module, `backend/apps/ai/tests/measurement_inputs.py` (not collected: its name does not start with `test_`). It writes a manifest of three items (two every role reads, one only the Administrator role reads) and a thread set of three two-turn threads (one ordinary, one scoped, one topic change) into the test's own `tmp_path`. The set names its manifest by absolute path: the harness joins that name to its own folder, and pathlib keeps an absolute right-hand side as it is.

| File | Test | Cases | Was | Now |
|---|---|---|---|---|
| `test_measurement_scripts.py` | `test_the_corpus_gate_passes_exactly_the_manifest` | 1 | The 25 titles of `corpus/objective-02/manifest.json` | Three invented titles in `manifest_titles()`; the `== 25` check is dropped |
| `test_measurement_scripts.py` | `test_the_corpus_gate_refuses_a_database_after_nfr09s_uploads` | 1 | The same | The same |
| `test_measurement_scripts.py` | `test_the_corpus_gate_refuses_a_missing_item_a_duplicate_an_orphan_and_another_model` | 1 | The same | The same |
| `test_measurement_scripts.py` | `test_a_malformed_question_is_refused` | 7 | The thirty-question set, mutated | `scripts/citation_questions.json`, the placeholder set, mutated the same way; each mutation still produces its message |
| `test_measurement_scripts.py` | `test_a_repeated_id_is_refused` | 1 | The thirty-question set | The placeholder set |
| `test_measurement_scripts.py` | `test_the_harness_refuses_a_run_without_a_dump_hash_before_anything_else` | 1 | `--questions` naming the thirty-question set | No `--questions`, so the harness's default, the placeholder set |
| `test_measurement_scripts.py` | `test_the_harness_refuses_a_malformed_question_set` | 1 | The thirty-question set, mutated | The placeholder set, mutated the same way |
| `test_measurement_scripts.py` | `test_snapshot_refuses_an_output_folder_inside_a_checkout` | 1 | `backend/corpus/objective-02/runs/never-created-by-this-test` | `backend/never-created-by-this-test` |
| `test_fr13_measurement_scripts.py` | `test_a_malformed_thread_set_is_refused` | 13 | The frozen thread set and manifest | The synthetic pair. The unmutated set is now asserted valid first, which `test_the_thread_set_validates` used to show. Each case's thread and item are synthetic ones, of the same kind except in two cases, because the synthetic set has no previous-answer thread and one ordinary thread: "must resolve the reference" mutated the previous-answer `t09` and now mutates the ordinary thread, and "not readable by Employee" mutated the ordinary `t03` and now mutates the topic-change thread. In the "is not asked by" case, the second, valid `http_check` entry names the topic-change thread where it named a second ordinary one. Each message is the same |
| `test_fr13_measurement_scripts.py` | `test_the_thread_run_refuses_without_a_dump_hash_before_anything_else` | 1 | The frozen thread set | The synthetic set |
| `test_fr13_measurement_scripts.py` | `test_the_thread_run_refuses_the_question_set_options` | 1 | The same | The same |
| `test_fr13_measurement_scripts.py` | `test_the_thread_run_refuses_a_malformed_thread_set` | 1 | `t06`'s follow-up made readable by an Employee | The synthetic scoped thread's follow-up made readable by an Employee |
| `test_fr13_measurement_scripts.py` | `test_a_recorded_run_never_overwrites_a_record` | 1 | The frozen thread set | The synthetic set; the existing record is `record.json`, so it is not the set's own file |
| `test_fr13_measurement_scripts.py` | `test_a_recorded_thread_run_refuses_kmp_before_flm` | 1 | The frozen thread set | The synthetic set, which passes the set's gate so the database gate is reached |
| `test_fr13_measurement_scripts.py` | `test_a_recorded_thread_run_refuses_callready_before_flm` | 1 | The same | The same |
| `test_fr13_measurement_scripts.py` | `test_the_thread_run_refuses_when_flm_is_not_there` | 1 | The same | The same |
| `test_fr13_measurement_scripts.py` | `test_a_thread_run_embeds_and_prompts_what_compose_returns` | 1 | Thread `t03` | The synthetic ordinary thread |
| `test_fr13_measurement_scripts.py` | `test_a_thread_run_reports_and_records_every_run` | 1 | Threads `t03` and `t06`, 12 runs | The synthetic ordinary and scoped threads, still 12 runs (4 and 8); the record is written to `record.json` |
| `test_fr13_measurement_scripts.py` | `test_the_harness_records_that_it_ran_in_process` | 1 | `server_record.in_process` | `measurement_record.in_process`, the same function, moved |
| `test_summarisation_prompt.py` | `test_the_corpus_transcripts_are_really_read`, renamed `test_the_demo_texts_are_really_read` | 1 | 18 corpus transcripts, each over 200 words | The nine files of `demo-data/`: every `.txt` under `job-ads/` and `resume/`, `demo-set.json` and both prep cards. At least nine, none empty, every group present. The folder is the loader's `default_data_directory()` |
| `test_summarisation_prompt.py` | `test_the_examples_speakers_are_in_no_corpus_transcript_and_not_on_the_roster`, renamed `test_the_examples_speakers_are_in_no_demo_text_and_name_no_demo_contact` | 1 | The transcripts and `corpus/objective-04/roster.json` | The demo texts, and the words of every contact's name and every `whoCalled` in `demo-set.json` |
| `test_summarisation_prompt.py` | `test_the_examples_subject_matter_is_in_no_corpus_transcript`, renamed `test_the_examples_subject_matter_is_in_no_demo_text` | 7 | The transcripts | The demo texts |
| `test_classification_prompt.py` | `test_the_example_values_appear_in_no_real_scheme` | 1 | The departments and tags of `corpus/objective-02/manifest.json`, and the inline `SCHEME` | The inline `SCHEME`, and the employers and role types of `demo-set.json` |

Three tests were renamed because their old names said "corpus transcript" or "roster", which they no longer read.

Each demo-data re-point was shown to fail when its input collides. With a scratch script that changed nothing in the tree, a planted "Wren" in a demo text, "plum" in a demo text, "odile" among the contact words, an empty folder, and "Kelp" in an employer each made the matching test fail, and the unchanged data passed.

### Edited, not re-pointed

| File | Test | What changed |
|---|---|---|
| `backend/apps/meetings/tests/test_summary_retry_queue.py` | `test_every_caller_in_the_application_passes_a_claim` | `scripts/objective04_run.py` is gone from its list of callers. It still finds 6 calls (2, 3 and 1 in the three remaining files), the floor it asserts, each passing a claim |
| `backend/apps/api/tests/test_request_body_bound.py` | `test_every_documented_serve_command_sets_waitress_ceiling` | It no longer reads `tests/load/README.md`. It still finds both runbooks, each with the ceiling flag |
| `backend/apps/ai/tests/test_measurement_scripts.py` | `test_a_scoped_runs_alternatives_go_only_to_the_role_that_expects_the_answer` | Strengthened, at the audit's request, because it now holds what the frozen set's scoped questions showed: it asserts that `question_set.problems()` accepts the role-"both" question, the Administrator run's id `s9@Administrator`, its `expects_answer` (true), its `expected_answer` and its alternative, and the Employee run's id `s9@Employee`, its `expects_answer` (false), no expected answer and no alternatives. With a scratch script, it failed when the Employee's run was made to expect the answer and when the validator refused the question |

### Added: 3 test cases

Both reviews of this ticket found a property whose only test had gone, so two tests were added. Each was shown to fail against a broken copy of the code it tests (a scratch script handed the test a module with the behaviour broken, and changed nothing in the tree), and to pass against the real one.

| File | Test | Cases | What it holds |
|---|---|---|---|
| `backend/apps/ai/tests/test_fr13_measurement_scripts.py` | `test_only_an_employees_scoped_follow_ups_carry_the_restricted_phrases_and_one_in_an_answer_leaks` | 1 | How `thread_set.expand_runs` derives the restricted phrases of rule part 7d, on the synthetic set: the Employee's three runs of the scoped follow-up carry exactly that follow-up's phrases, and the Administrator's four runs and the Employee's first turn carry none. A restricted phrase in the Employee's verified answer is then scored a leak, and the same sentence in the Administrator's answer, citing the restricted item, is the correct answer. It failed when every run, or no run, was given the phrases. The security review's M1: the scoring tests build their runs by hand and never call `expand_runs` |
| `backend/apps/ai/tests/test_measurement_scripts.py` | `test_the_record_command_refuses_a_protected_database_before_asking_flm` | 2 | `measurement_record.py`'s own `main()` refuses `kmp` and `callready`, writes no record, and never imports `check_flm` (made unimportable in the test). It failed when `main()` no longer called the guard. The security review's R2: C-10's pointer says every caller still in the tree is tested, and this caller was not |

## Dropped tests of properties CallReady still needs, and the kept tests that hold them

Every other dropped test was a test of a removed script's own behaviour, or of the frozen data's own content, and nothing kept depends on either.

| Dropped test | The property | Held by (file and test) |
|---|---|---|
| `test_seed_objective02_tags.py::test_the_linked_mode_marks_grown_the_values_only_restricted_material_carries` | A tag value carried only by material some role cannot read is marked grown, so the tag scheme does not disclose it (invariant 1, D-105) | The rule, for the one path left that applies it: `backend/apps/documents/tests/test_migration_0011_grown_backfill.py::test_0011_marks_exactly_the_tags_no_source_every_role_reads_carries_and_its_reverse_does_nothing` (documents and meetings, held and removed links). The withholding: `backend/apps/documents/tests/test_classification_scheme.py::test_a_tag_linked_only_to_an_administrator_only_document_is_withheld_from_an_employee_visible_one`, `::test_a_grown_tag_is_in_only_where_every_audience_role_reads_a_source_carrying_it` and `::test_a_tag_linked_only_to_a_restricted_meeting_is_withheld_the_table_admits_both_source_types` |
| `test_seed_objective02_tags.py::test_the_scheme_only_mode_marks_nothing` | Unlinked seeded values are vocabulary, none grown, in every scheme | `backend/apps/documents/tests/test_classification_scheme.py::test_an_unlinked_seeded_topic_is_in_every_scheme`, `::test_unlinked_project_and_process_tags_are_still_vocabulary`, `::test_an_unlinked_seeded_tag_is_vocabulary_only_and_in_both_schemes` |
| `test_classification_scheme.py::test_the_objective_05_scheme_only_seed_puts_all_its_topics_in_the_scheme` | The same | The same file: `::test_an_unlinked_seeded_topic_is_in_every_scheme`, `::test_unlinked_project_and_process_tags_are_still_vocabulary` |
| `test_request_body_bound.py::test_objective_02s_oversized_item_still_reaches_the_view` | An upload just over the upload ceiling is refused by the view's JSON 413, not by Waitress at the headers | `backend/apps/api/tests/test_request_body_bound.py::test_waitress_ceiling_sits_just_above_the_upload_ceiling_and_far_below_its_default` (2 MiB of room), `::test_waitress_refuses_a_body_at_the_ceiling_before_reading_it`, `::test_an_oversized_upload_is_refused_unread` |
| `test_request_body_bound.py::test_the_measurement_scripts_tell_the_server_to_start_with_the_ceiling` | Every serve command a person is told to run sets the ceiling | `backend/apps/api/tests/test_request_body_bound.py::test_every_documented_serve_command_sets_waitress_ceiling`. The script's own copy of the value is gone, so nothing is left to drift |
| `test_load_test_timeout_agreement.py::test_the_k6_copy_of_the_slot_timeout_equals_the_servers` and `::test_the_k6_ask_timeout_is_the_slot_timeout_plus_a_margin` | The server half: the ask slot expires after generation's worst case plus a margin. The client half: a client waits longer than the slot | The server half: `backend/apps/api/tests/test_ask_in_flight.py::test_the_slot_expires_after_generations_worst_case_plus_the_margin`. The client half has no test in the tree; it is carried forward below |
| `test_measurement_scripts.py::test_every_scoped_question_expects_the_answer_for_the_administrator_and_none_for_the_employee` | A question asked by both roles expands to an Administrator run that expects the answer and an Employee run that expects none | `backend/apps/ai/tests/test_measurement_scripts.py::test_a_scoped_runs_alternatives_go_only_to_the_role_that_expects_the_answer`, strengthened in this ticket. It asserts that `question_set.problems()` accepts one role-"both" question; that the Administrator run is `s9@Administrator`, with `expects_answer` true, the expected answer and its alternative; and that the Employee run is `s9@Employee`, with `expects_answer` false, no expected answer and no alternatives. It shows this on one question; the dropped test showed it on the frozen set's four |
| `test_measurement_scripts.py::test_the_thirty_question_set_validates` and `::test_the_frozen_set_gives_every_answerable_question_its_alternatives_and_validates` | The validator accepts a valid set: one-role questions, accepted alternatives, and role-"both" questions | One-role questions: `backend/apps/ai/tests/test_measurement_scripts.py::test_the_placeholder_set_still_expands_as_it_always_measured`. Accepted alternatives: `::test_accepted_must_be_a_list_of_alternatives_beside_an_expected_answer`. A role-"both" question: `::test_a_scoped_runs_alternatives_go_only_to_the_role_that_expects_the_answer` |
| `test_fr13_measurement_scripts.py::test_the_thread_set_validates` | The thread validator accepts a valid set | `backend/apps/ai/tests/test_fr13_measurement_scripts.py::test_a_malformed_thread_set_is_refused`, which now asserts the unmutated synthetic set valid before each mutation |
| `test_fr13_measurement_scripts.py::test_every_follow_up_but_the_topic_change_is_spelled_out_differently` | The validator's rules on spelled-out forms | `backend/apps/ai/tests/test_fr13_measurement_scripts.py::test_a_malformed_thread_set_is_refused`, its cases "must resolve the reference" and "its spelled-out form is itself" |
| `test_fr13_measurement_scripts.py::test_no_administrator_only_phrase_is_in_anything_an_employee_can_read` | That a restricted phrase in an Employee's answer is a leak: which phrases are restricted is derived by `expand_runs`, and the rule scores them. (That no such phrase was in anything an Employee could read was a property of the frozen data, and went with it) | The derivation, and a leak scored from it: `backend/apps/ai/tests/test_fr13_measurement_scripts.py::test_only_an_employees_scoped_follow_ups_carry_the_restricted_phrases_and_one_in_an_answer_leaks`, added in this ticket. The scoring: `::test_an_employee_on_a_scoped_follow_up_is_correct_only_unanswered_and_without_a_leak`, `::test_an_out_of_scope_chunk_or_partial_match_is_a_leak_even_when_correct_otherwise`, `::test_scoping_is_shown_only_when_both_roles_hold_and_nothing_leaks` |
| `test_fr13_measurement_scripts.py::test_a_reply_naming_an_out_of_scope_source_is_a_leak` | The HTTP check's reading of a reply. The server property behind it, that no reply names an out-of-scope source, is the platform's | `backend/apps/api/tests/test_fr11_scoping.py::test_no_trace_of_a_restricted_passage_on_any_exit_from_the_answer_path`, `::test_an_employees_reply_is_byte_identical_whether_the_restricted_material_exists`, `::test_no_restricted_title_snippet_or_identifier_reaches_an_employees_search` |
| `test_fr13_measurement_scripts.py::test_the_http_check_refuses_kmp_even_unrecorded` and `::test_the_http_check_refuses_callready_even_unrecorded` | C-10's guard, through a removed caller | The guard: `backend/apps/ai/tests/test_measurement_scripts.py::test_kmp_is_refused_whatever_its_case`, `::test_callready_is_refused_whatever_its_case`, `::test_callready_is_refused_by_exact_name_as_kmp_is`. Its callers that stay: `backend/apps/ai/tests/test_measurement_scripts.py::test_the_record_command_refuses_a_protected_database_before_asking_flm` (added in this ticket); `backend/apps/ai/tests/test_fr13_measurement_scripts.py::test_a_recorded_thread_run_refuses_kmp_before_flm` and `::test_a_recorded_thread_run_refuses_callready_before_flm`; `backend/apps/ai/tests/test_measurement_scripts.py::test_snapshot_refuses_kmp`, `::test_snapshot_refuses_callready`, `::test_create_refuses_callready`, `::test_restore_refuses_a_protected_database_even_given_a_verified_snapshot_of_it`; `backend/apps/documents/tests/test_classify_documents_command.py::test_the_callready_database_is_refused`; `backend/apps/documents/tests/test_summarise_documents_command.py::test_the_callready_database_is_refused`; `backend/apps/meetings/tests/test_summary_commands.py::test_a_protected_database_is_refused_and_nothing_is_summarised` |
| The apply-layer premises inside `test_objective05_verify.py` | FR-10 outside the scheme: a Topic is proposed, a Project or Process value is discarded, a Topic longer than a tag name is discarded; a department is judged by its model's own threshold | `backend/apps/documents/tests/test_classification_d128.py::test_a_topic_outside_the_scheme_is_proposed_at_any_confidence_and_no_tag_is_created`, `::test_a_project_or_process_outside_the_scheme_is_discarded_at_any_confidence_and_no_tag_is_created`, `::test_a_topic_longer_than_a_tag_name_is_discarded_at_any_confidence_and_nothing_is_proposed`; `backend/apps/documents/tests/test_classification_apply.py::test_a_haiku_department_at_its_threshold_fills_a_blank_department_and_one_below_it_is_held`, `::test_on_haiku_the_type_and_the_tags_keep_the_shared_threshold_while_the_department_uses_its_own` |
| `test_create_load_test_users.py::test_it_refuses_a_password_that_fails_fr_01s_rules_and_never_echoes_it` | FR-01's password rules | `backend/apps/accounts/tests/test_validators.py::test_each_rule_is_enforced_on_its_own`, `::test_every_unmet_rule_is_reported_at_once` |
| `test_nfr08_k6_scoring.py::test_a_503_is_a_result_counted_as_a_miss_slower_than_any_answer` | k6's scoring of a 503. Behind it, the server's 503 on a provider outage (NFR-19) | `backend/apps/api/tests/test_ask.py::test_a_provider_outage_is_503_with_an_informative_notice` |

### Against condition 1

No dropped test exercises a route's role check, the retrieval candidate set, or the dual-role matrix. The dropped tests that mention a role or scoping test a measurement instrument or its frozen data: a question set's expansion, a thread set's validation, the HTTP check's reading of a reply, the seed script's marking. The server's own RBAC, FR-11 scoping and dual-role tests are untouched. The seed script's marking is the one dropped test that touched disclosure. It could not be re-pointed, because no kept code but migration 0011 applies that rule to values already linked, and no kept code writes tags in bulk: the S2-6 demo loader writes none. (FR-10's `_bring_into_use` in `backend/apps/documents/classification.py` marks grown a value that comes into use through a name, a different rule with its own tests in `backend/apps/documents/tests/test_classification_grown.py`, such as `test_apply_tags_name_form_marks_the_topic_it_links_grown`.) The marking rule is held by 0011's test and its effect by the scheme tests above.

`exclusion_dev_check.py` checked D-108's knowledge-gap permission exclusion during development and had no tests of its own. The exclusion itself is tested in `backend/apps/retrieval/tests/test_knowledge_gaps.py`, under "The exclusion (D-108)", which this ticket does not touch.

## Decided in this ticket: the thread set keeps its `http_check` rule

`thread_set.problems` still requires two or three `http_check` entries (D-86 decision 6), and `thread_set.http_check_entries` stays, although nothing consumes either now that `conversation_http_check.py` is gone. Keeping them means a thread set restored from history still validates unchanged, and the format is not forked into a capstone version and a CallReady one. `measurement_inputs.py` carries its two entries only to satisfy that rule, and says so.

`test_the_http_check_threads_are_frozen_with_the_set` asserted that `http_check_entries` returned the frozen set's three entries: a property of the frozen data read through that accessor, not of the validator. It went with the data, and `http_check_entries` now has no test of its own. The validator's rule is still tested by `test_a_malformed_thread_set_is_refused`, in its cases "is not asked by" and "http_check names 2 to 3".

## The scripts that stay, and the kept code that uses each

| Script | Kept code that imports, runs or reads it |
|---|---|
| `measurement_record.py` | Imported by `citation_harness.py`, `snapshot_measurement_db.py` and the `classify_documents`, `summarise_documents` and `summarise_meetings` commands. Holds C-10's guard, and now `in_process()`. Tested by `test_measurement_scripts.py` (its own `main()` included, since this ticket) and `test_fr13_measurement_scripts.py` |
| `check_flm.py` | Imported by `citation_harness.py`, `snapshot_measurement_db.py` and `measurement_record.py`'s own `main()`. Imported and tested directly by `test_measurement_scripts.py`, and by `test_fr13_measurement_scripts.py`'s harness runs. Read as text by `test_flm_base_url_default.py`. `backend/CLAUDE.md` section 4 and `backend/README.md` tell the reader to run it before any use of FLM |
| `citation_harness.py` | Read as text by `test_prompt_is_not_duplicated.py` and `test_observer_is_not_used_in_application_code.py`; run and imported by both measurement test files. `.claude/agents/rag-pipeline.md` requires it |
| `question_set.py` | Imported by `citation_harness.py` and `thread_set.py`; tested by `test_measurement_scripts.py` |
| `thread_set.py` | Imported by `citation_harness.py`; tested by both measurement test files |
| `citation_questions.json` | The harness's default question set; read by `test_measurement_scripts.py` |
| `snapshot_measurement_db.py` | Imports `check_flm.py` and `measurement_record.py`; tested by `test_measurement_scripts.py`, including C-10's refusals and the container checks |
| `register_knowledge_gap_schedule.ps1` | Read by `test_knowledge_gap_schedule.py` and `test_schedule_scripts.py`; the alpha runbook's step 9 |
| `register_meeting_summary_schedule.ps1` | Read by `test_summary_commands.py` and `test_schedule_scripts.py`; the alpha runbook's step 10 |
| `verify_schema_diagram.py` | No kept code imports it. It checks the `.puml` schema diagrams against the migrations and serves no corpus; C-11 kept it for that reason |

Six of them said, in the present tense, something about a removed file that was no longer true, and were corrected in this ticket, in their docstrings and comments only:

- `measurement_record.py`: its docstring (its users are now the harness, the snapshot script and the three commands) and the `git_tracked_changes` docstring (`run.ps1`'s rule).
- `citation_harness.py`: three passages of its module docstring and one comment. The HTTP check as "the run that goes through the server"; the measured question run, introduced as "the exact commands" the runbook gives, which now says the runbook records the capstone's measured runs and the thirty-question set is at `08e8552`; `--threads` as running "on the frozen two-turn threads of" the corpus file, which now says the set is at `08e8552`; both examples are now introduced as their set's measured run. And the comment saying the thirty-question set "asks" each scoped question as both roles, which now describes the role-"both" shape. Its first docstring line, which `argparse` reads, is unchanged, and no string literal other than the module docstring was touched.
- `check_flm.py`: its module docstring, two comments and the `print_version` docstring (`run.ps1` as the reader of its output and the holder of its pinned version). The docstring now says exactly what the test pins: on a run whose checks fail, a `RESULT: FAIL` line, no `RESULT: PASS` line, and no other line starting with `RESULT`; the PASS line's "against <URL>" is read by a person and pinned by no test.
- `thread_set.py`: its docstring said the frozen file holds the threads, and that `test_fr13_measurement_scripts.py` checks the scoring rule's text against the code. It now says the frozen set and the rule's text are at `08e8552`, that `score` and `summarise` implement the rule and are its only statement in the tree, that no test reads the text, and that the tests check the scoring behaviour on hand-built runs and observations and on runs `expand_runs` makes from the synthetic set.
- `question_set.py`: its docstring named the removed thirty-question file as one of the two shapes read. It now says the file is at `08e8552` and the shape is still read.
- `snapshot_measurement_db.py`: its docstring said the thirty questions run before the load test. It now says they ran, and that both are in history. Its first line, which `argparse` reads, is unchanged.

Each now names the removed file only to say it is gone. The two measured-run command examples in `citation_harness.py`'s docstring keep their `corpus\` paths, as the record of those runs, and are listed below.

## The suite before and after, on this machine

| | Before (`08e8552`) | After |
|---|---|---|
| Collected | 7687 | 7511 |
| Dual-role coverage | 71/71 protected endpoints | 71/71 protected endpoints |

How the "before" figures were established: `pytest --collect-only` at `08e8552` collects 7687 tests. The orchestrator's last full run before that commit's final edits showed 7686 passed, 0 failed, and 71/71. Those edits then replaced one test with two, which is the one-test difference, and the four files they touched passed (254 tests).

How the "after" figures were established: a full `pytest` run in `backend/` on this machine, made by the orchestrator before this ticket's last round of corrections to comments, docstrings and documents, passed 7511 tests with 0 failed and printed "Dual-role coverage: 71/71 protected endpoints exercised from both Employee and Administrator sessions (100.0%)". 7511 is 7687, less the 179 removed cases, plus the 3 cases added in this ticket; the 47 re-pointed cases keep their number, and the strengthened test is still one case. The dual-role figure held because the only request any removed test sent through the test client was `POST /api/auth/login`, which is `AllowAny` and not counted by the matrix, and no added test sends a request.

The last round changed no line that holds code. The files it touched, and every test that reads them, were then run again in one process, `pytest -q` in `backend/` on these 21 files: 983 passed, 0 failed.

- `apps/ai/tests/`: `test_summarisation_prompt.py`, `test_classification_prompt.py`, `test_prompt_is_not_duplicated.py`, `test_observer_is_not_used_in_application_code.py`, `test_measurement_scripts.py`, `test_fr13_measurement_scripts.py`, `test_flm_base_url_default.py`, `test_classification_loop.py`, `test_classification_schema.py`, `test_boundary.py`
- `apps/api/tests/`: `test_request_body_bound.py`, `test_document_browse.py`, `test_fr10_tag_vocabulary.py`
- `apps/documents/tests/`: `test_classification_scheme.py`, `test_classification_grown.py`, `test_classify_documents_command.py`, `test_summarise_documents_command.py`
- `apps/meetings/tests/`: `test_summary_verification.py`, `test_summary_commands.py`
- `apps/applications/tests/test_links.py` and `apps/core/tests/test_constants.py`

After that run, a collect-only pass of the whole suite collected 7511, and `manage.py makemigrations --check --dry-run` detected no changes.

**Why this machine and CI differ.** CI (`.github/workflows/backend.yml`, on `ubuntu-latest`) collects the same tests; what differs is which of them run. Before the removal, the three cases of `test_nfr08_k6_scoring.py` ran here, where k6 is installed, and were skipped in CI, whose runner has no k6. They are gone, so that difference is gone. The others are unchanged by this ticket:

- **Five cases run here and are skipped in CI.** The three marked `WINDOWS_ONLY` in `test_measurement_scripts.py` (`test_this_checkouts_folder_is_accepted_however_the_label_spells_it`, ids `other-case`, `forward-slashes` and `forward-slashes-upper-trailing`), and the two cases of `test_schedule_scripts.py::test_the_registered_task_runs_on_battery`, which need `powershell.exe` and so look for it only on Windows.
- **`test_demo_data.py::test_a_path_that_resolves_outside_the_data_folder_is_refused` runs on both.** It needs a directory link and skips only where neither a symbolic link nor a junction can be made. It ran here (Windows, without the right to make a symbolic link, falls back to a junction); on Linux an unprivileged process can make a symbolic link.
- **Two conditions depend on the interpreter, not the platform, and skipped nothing here.** The digit-limit cases skip only under `PYTHONINTMAXSTRDIGITS=0`, which neither this machine nor CI's job sets. The recursion case in `test_schema.py` skips where the interpreter's JSON decoder cannot follow its depth; it ran here, and CI runs the same Python minor version (3.12), but that it runs there has not been checked.

On 2 December 2026 every file holding one of these conditions was run here with skips reported: 607 passed, none skipped.

## The last commit that holds the files

**`08e8552`** (S2-6), the last commit before the removal, holds every removed file. To recover one:

```powershell
# Every removed file, by name
git ls-tree -r --name-only 08e8552 -- backend/corpus backend/tests/load backend/scripts backend/apps/accounts/management

# Read one without restoring it
git show 08e8552:backend/scripts/server_record.py

# Put one file or folder back in the working tree
git restore --source 08e8552 -- backend/corpus/objective-02
```

C-11's cautions apply to what comes back: the recovered files are the capstone's records, and some name the capstone's own folders and database. A recovered corpus document comes back as an ignored file, because the root `.gitignore` no longer has an exception for the corpus folders, so committing one again would need `git add -f`.

## Kept files that still cite removed paths

The dividing line: a statement that a removed file, script, command or test exists, reads, holds, checks or counts something, written in the present tense and no longer true, was corrected. A comment that records where a value or a decision came from, and a history document, were left as written. Both lists come from searches of `backend/scripts/`, `backend/apps/` (code and tests) and `backend/docs/` after the removal. No executable reference to a removed path was found anywhere in `backend/apps`, `backend/scripts` or `backend/config`.

The two lists are what the build of this ticket and its three audit rounds found; each round found a few more. Completeness is not claimed. A stale mention found later is corrected in the ticket that meets it.

### Corrected in this ticket

Comments, docstrings and document text only. Each now says what is true now, or puts the removed file in the past tense:

- **Kept scripts:** `backend/scripts/measurement_record.py`, `citation_harness.py`, `check_flm.py`, `thread_set.py`, `question_set.py` and `snapshot_measurement_db.py`, as described under "The scripts that stay".
- **Application code:**
  - `backend/apps/api/authentication.py`: its docstring said the measurement scripts and the load test send the CSRF header. It now says the two that sent writes, and the load test, did until C-16.
  - `backend/apps/documents/classification.py`: two docstring passages, the seed script's linked mode as setting `grown`, and `objective05_verify.py` as counting a discarded Topic.
  - `backend/apps/documents/models.py`: the comment on `Tag.grown`, the seed script's linked mode as setting it.
  - `backend/apps/documents/management/commands/classify_documents.py`: its docstring, `objective05_verify.py` as counting a departure.
  - `backend/apps/ai/summarisation.py`: the comment above the worked example, which said `test_summarisation_prompt.py` checks the example's words against the Objective 04 and demonstration transcripts. It now says the test checks them against the demo data (the job ads, the resume, `demo-set.json` and the prep cards) and the demo contacts' names, and that the transcripts were checked until C-16.
- **Tests:**
  - `backend/apps/ai/tests/test_measurement_scripts.py`: the comment on `check_flm.py`'s `RESULT` prefixes, which named `run.ps1` as their reader, and the docstring of `test_the_corpus_gate_refuses_a_database_after_nfr09s_uploads`, which said the questions run before the load test.
  - `backend/apps/api/tests/test_request_body_bound.py`: the docstring of `test_a_token_in_a_form_field_is_not_accepted`, which said the measurement scripts and the load test use the header. It now names the two scripts that sent writes.
  - `backend/apps/ai/tests/test_classification_loop.py` and `backend/apps/ai/tests/test_classification_schema.py`: one docstring each, naming `classification_dev_sweep.py` and `objective05_verify.py` as writing or copying a message. "The two bulk tools" is now one.
  - `backend/apps/documents/tests/test_classification_scheme.py`: two comments, the seed's linked mode as marking values grown.
  - `backend/apps/documents/tests/test_classification_grown.py`: one comment, the seed script as running after a classification.
  - `backend/apps/api/tests/test_document_browse.py`: one docstring, the seed script as linking tags.
  - `backend/apps/api/tests/test_fr10_tag_vocabulary.py`: the docstring of `propose`, the seed script as running.
  - `backend/apps/meetings/tests/test_summary_verification.py`: one comment, the capstone's transcripts as being in this repository.
- **Documents:**
  - `backend/docs/ai-provider.md`: three passages. The copies of the harness kept with three runs under `corpus/` as callers in the repository (they are run outputs, in history since C-11); `classification_dev_sweep.py` as measuring and recording; and `test_classification_prompt.py` as checking the example's values against "the corpus manifest", which now names the test's own scheme and the demo set's employers and role types.
  - `backend/docs/schema-v1.md`: the `grown` row, the seed script's linked mode as setting it.

### Left as written

- **Comments and docstrings that record a derivation,** citing a removed path, or a removed data set by name: `backend/apps/core/constants.py` (its docstring now says so, and names `ee5ba12` and `08e8552`), `backend/apps/core/tests/test_constants.py`, `backend/apps/ai/attempt_log.py`, `backend/apps/ai/schema.py`, `backend/apps/ai/tests/test_classification_sections.py`, `backend/apps/ai/tests/test_classification_prompt.py`, `backend/apps/retrieval/gaps.py`, `backend/apps/retrieval/partial_matches.py`, `backend/apps/retrieval/pipeline.py`, `backend/apps/retrieval/ranking.py`, `backend/apps/retrieval/tests/test_pipeline.py`, `backend/apps/retrieval/tests/test_partial_matches.py`, `backend/apps/retrieval/tests/test_ranking.py`, `backend/apps/retrieval/tests/test_knowledge_gaps.py` (about line 671, the HTTP check's threads), `backend/apps/meetings/tests/test_owners.py` (about line 25, the Objective 04 roster), `backend/apps/ingestion/tests/test_chunking.py` (about line 236, Objective 02's corpus), `backend/apps/documents/tests/test_classification_scheme.py` (about line 189, the scheme Objective 05 was measured with) and `backend/apps/ingestion/signatures.py`.
- **The present-tense comments in `backend/apps/core/constants.py`,** for example at about lines 39 ("larger than any document this corpus holds"), 73 ("the corpus PDFs are 3-38 KB files"), 374 (`scripts/ingest_objective02.py` "generates" the oversized item) and 849 ("larger than every corpus document but D04"), for a different reason: the plan for this ticket allowed one change to that file, the docstring paragraph, and that paragraph tells the reader its comments cite files no longer in the tree.
- **Trailing comments on lines that hold code:** `backend/apps/api/tests/test_fr10_tag_vocabulary.py` (two `# the seed, run after`) and `backend/apps/documents/tests/test_classification_grown.py` (`# as the seed creates it`). Each labels what its line simulates. Correcting it would change a line that also holds code, which the round of corrections that met them, made while no test could be run, did not allow.
- **A test name:** `backend/apps/ai/tests/test_measurement_scripts.py::test_flm_version_reads_the_cli_the_way_run_ps1_does` still names `run.ps1`. Renaming it would change a node id, and no test could be run in the round of corrections that met it to confirm the rename. What it tests, `check_flm.flm_version`, stays.
- **The kept harness's usage examples:** the two measured-run command lines in `backend/scripts/citation_harness.py`'s docstring keep their `corpus\` paths, as the record of those runs.
- **Documents:** `backend/docs/measurement-runbook.md` and `backend/docs/alpha-deployment.md` (each with a dated note saying what can no longer be run), `backend/docs/ai-provider.md` (its records of measured runs, and "before any measurement, load test or demonstration"), `backend/README.md` (the dated sentences this ticket wrote, and the same instruction) and `backend/CLAUDE.md` (the same instruction, in section 4).
- **History:** `backend/docs/decisions.md`, `backend/M6-BUILD-PROMPT.md`, `backend/docs/flm-baseline.md`, the `stage-4-*` and `stage-5-*` audits, and C-01, C-10 and C-11, each of which now has a dated pointer to this note.
- **This ticket's own comments,** which name what went so that a reader can follow it: `backend/apps/ai/tests/measurement_inputs.py`, and the edited parts of `test_measurement_scripts.py`, `test_fr13_measurement_scripts.py`, `test_summarisation_prompt.py`, `test_classification_prompt.py` and `test_request_body_bound.py`.

Two other kinds of mention were checked and belong to neither list: "the corpus" meaning whatever the database has indexed, which is most uses in `backend/apps/`, and "a seed" meaning any seeding, as in `test_classification_scheme.py`'s "as a seed makes it".

## What capability is lost

- **Re-deriving the tuned values.** Every value in `backend/CLAUDE.md` section 5 that was measured on the corpus or its development sets stands as measured, and cannot be re-derived from the working tree. Doing so needs a development set built from CallReady's own synthetic data, or the capstone's restored from history (`backend/CLAUDE.md` section 5's dated note).
- **The end-to-end ingestion check through a running server** (`ingest_objective02.py`), and FR-13's check through the server (`conversation_http_check.py`). The API tests still cover ingestion and conversations in-process.
- **The load tests** (NFR-08's p90 and NFR-09's concurrency) and the observed record of the server a run went through. Hosting (CR-07; S3-2 and S3-5) will need its own check of the deployed server.
- **The scoring rule's written text.** FR-13's scoring rule (version 2) was written in the frozen `corpus/objective-02/threads.json`, and its text is in git history only, at `08e8552`. `thread_set.score` and `thread_set.summarise` are its only statement in the working tree, and no test reads the text: the kept tests check the scoring behaviour, on hand-built runs and observations and on the synthetic set.
- **The bulk tag seeder.** A fresh database has an empty tag list and an empty department list: `documents 0015` seeds departments only from documents already stored. FR-10 handles that: it classifies against the empty scheme, proposing Topics for a person to confirm and discarding the rest, and an Administrator adds values on the Tags page.

## Carry-forwards

- **Code that writes tag links in bulk** must apply migration 0011's rule, marking grown every value it links that no source every role reads carries, and must carry its own test of that. That covers a CallReady seeder, and the capstone's `seed_objective02_tags.py` if it is restored from history: it applied the rule itself, and its test went with it.
- **CR-07 needs its own check of the deployed server's `DEBUG` setting (S3-2 builds it, S3-5 reviews it).** `server_record.py` checked it (an unmatched `/api/` path answered by handler404's JSON 404 means `DEBUG` is off), but it was a measurement tool, run by hand or by `run.ps1`, and it is gone. [6 December 2026, C-21: S3-2a built it as hosted.E001 in `backend/apps/core/checks.py`. It reads the `DEBUG` setting of the process it runs in, only when `CALLREADY_HOSTED` is on, and refuses to start or to serve: `manage.py check` and the commands that run Django's checks stop, and `config/wsgi.py` raises before any WSGI server gets the application. The hosted stack writes `CALLREADY_HOSTED` on and `DEBUG` off in `deploy/compose.yml`. It does not look at a server from outside, as `server_record.py` did, and it says nothing about a process started without the flag.]
- **A client that gives up on an ask before the server's slot expires** sees the account's next asks refused as in flight until the server finishes, which is what made NFR-08's first run invalid. k6 was the client that test protected. For any client of `POST /api/ask` that sets a timeout: it must stay above `ASK_SLOT_TIMEOUT_SECONDS` (`backend/apps/api/ask_slot.py`), and a test should tie the two, as `test_load_test_timeout_agreement.py` did for k6. [Corrected at the Stage 2 audit, S2-7: this first named the phone's Retrofit client and S4-2. A device token cannot reach `POST /api/ask` (C-02, ruling 2), so the phone is not such a client today. The web app calls the route and sets no timeout of its own.]
