---
type: finding
title: Mutation evidence (each applied to the guarded code, tests run, then reverted)
description: '- Date existing GUIDs from now: 4 example tests and the stateful suite fail.'
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
---

- PUT feed before audio: 6 example tests (including the failure-at-step test) and the stateful suite fail.
- Prune without grace (delete = listing minus feed references): 4 example tests and the stateful suite fail.
- Grace 6 days instead of 7: `test_rerender_keeps_guid_and_pubdate_changes_url_and_old_object_waits_seven_days` fails.
- lsjson failure treated as empty: the lsjson refusal, failure-injection, offline and redaction tests fail.
- "feed lost" guard removed: `test_feed_lost_with_episode_objects_refuses_and_a_restored_feed_keeps_dates` fails.
- New items all dated `now` (no +i seconds): `test_new_batch_gets_now_plus_i_seconds_in_series_order` fails.
- Future-date guard removed: `test_publish_refuses_when_the_newest_live_date_is_far_in_the_future` fails.
- Removal without `--remove`: `test_removed_lessons_leave_the_feed_only_with_remove` and the stateful suite fail.
- Live item dropped when the MP3 is gone: `test_live_lesson_without_mp3_keeps_live_item_verbatim` and the stateful suite fail.
- Outdated MP3 skipped: `test_outdated_and_never_published_mp3_is_shipped` and the stateful suite fail.
- Dry run ignoring title changes, and dry run ignoring cover changes (two mutations): `test_dry_run_sees_title_description_and_cover_changes` fails.
- Retired entries not recorded: the retired, protocol-order and stateful tests fail.
- Go: confirmation removed, `--remove` not passed, and offline prefix ignored. `TestPublishAsksBeforeRemovingAndPassesRemove`, `TestPublish` and `TestOfflineShownInHeader` fail respectively.
