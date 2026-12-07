---
type: finding
title: Mutations each test was shown to fail against
description: '- Dry-run test: `--apply` forced on (the dry-run guard removed).'
date: "2026-12-07"
issue: 01M982A248F5FWYZDGNT5VKTNV
---

- Apply/verdicts test: `copy_chunks` made a no-op.
- Not-moved-or-deleted test: the old MP3 unlinked after its copy.
- Duplicate-id test: the duplicate check removed.
- `test_interrupted_apply_reaches_the_same_final_state`, `test_interrupted_after_chunks_and_mp3s...` and `test_failure_while_copying_mp3s...`: `strip_added` made a no-op. All three fail.
- "Compute verdicts after writing ids" (recomputing verdicts after `write_ids` inside `main`): the interruption tests do not catch it on their own, and cannot. `strip_added` makes that ordering harmless: recomputed verdicts are identical apart from the `write_id` flag, and the final file state is byte-identical. The mutation that removes the tolerance (`strip_added` no-op) is what the interruption tests catch. The ordering mutation itself is caught by the new `test_apply_reports_the_verdicts_computed_before_any_write`. The apply output must say "write into notes" and "write {id, inputs, body_sha}" for all 3 lessons. Under the mutation it prints "already in notes" and the test fails (1 failed, 10 passed).
- `strip_added(script_text, ADDED_SCRIPT)` replaced by plain `script_text` in the MP3 stamp check: caught by the new `test_id_already_added_to_a_legacy_script_does_not_unmatch_its_mp3` (a legacy script with an `id:` line added after its render must still match its old stamp). With the mutation the MP3 is not copied and the test fails. The new `test_apply_interrupted_between_script_writes_reaches_the_same_final_state` (apply dies after one of three script writes, rerun must equal an uninterrupted apply) does not catch this mutation, because `apply()` writes scripts last and a rerun sees "already" for MP3s copied earlier. It was shown to fail under a different mutation: scripts written before chunks and MP3s (it and `test_failure_while_copying_mp3s...` fail).
- The second-apply-changes-nothing test was not mutated on its own. The mutations above also break the rerun comparisons.
