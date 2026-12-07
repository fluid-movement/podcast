---
type: finding
title: Mutations each test was shown to fail against
description: Each mutation was applied to `plan.py` or `render.py` and reverted afterwards.
date: "2026-12-07"
issue: 01M982A20MSNKM025P36WPDJ20
---

- Dropped language from the chunk key: `test_each_audio_input_changes_plan_hash[language]` fails.
- Script frontmatter hashed into the plan: `test_feed_only_inputs_keep_plan_hash[script frontmatter]` and `test_script_frontmatter_edit_neither_resynthesizes_nor_outdates` fail.
- Output path computed after the render with `plan(lesson)` (stamp after the render): `test_edit_during_render_leaves_lesson_outdated` and the voice-swap test fail.
- Synthesis given the live voices wav instead of the snapshot: `test_voice_swap_during_render_stores_no_chunk_under_the_other_wav` fails.
- Other MP3s deleted before the encode: `test_other_mp3s_deleted_only_after_a_successful_encode` fails.
- tmp MP3 written to the final path in `episodes/`: the same test fails.
- Chunk cache hit disabled (chunks rewritten, everything re-synthesized): the render-twice, one-paragraph and never-rewritten tests fail.
- A `title=X` ID3 tag added: `test_mp3_has_chapters_and_no_id3_text_tags` fails.
- The table tests for the remaining inputs and the status JSON test were not mutated separately. They compare against the real `plan()`.
