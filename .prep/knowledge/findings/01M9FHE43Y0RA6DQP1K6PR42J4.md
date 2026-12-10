---
type: finding
title: Mutation results
description: Each mutation was applied to the guarded code and the named test failed.
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
---

All were reverted afterwards.
- Pauses left out of chapter starts: `test_assemble_is_in_plan_order_whatever_order_the_chunks_were_committed` fails.
- `done = e["index"]`: `test_done_counts_committed_chunks_and_never_decreases_out_of_order` fails.
- ETA from summed gaps since the previous event: `test_eta_comes_from_the_wall_clock_rate_of_computed_chunks` fails.
- Log read before the lock check: `test_a_render_ending_between_the_checks_is_not_reported_as_died` fails.
- `empty_tmp` call removed: `test_cache_tmp_is_emptied_when_the_render_takes_the_lock` fails.
- Go, TUI badges keyed by file name: `TestBadgesTellSameFileNamesApart` and `TestBadgesAndConfirm` fail.
- Go, `Progress.Done = Index`: `TestProgressDoneIsCommittedCount` fails.
- Python: `test_render_writes_jsonl_log_and_reports_done` and `test_render_progress_error_event` now expect ids (`s-01-a`).
- Python: `test_same_file_name_in_two_series_is_told_apart_by_id` covers the Python side of two lessons sharing a file name.
