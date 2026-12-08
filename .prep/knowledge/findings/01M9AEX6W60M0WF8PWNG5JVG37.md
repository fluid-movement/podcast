---
type: finding
title: Mutations that made the new tests fail
description: Each mutation was applied to the source on its own, the tests were run, and the source was then restored.
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
---

The test run used `-k "landing or prune_keeps or dry_run_reports_a_missing"`, except the no-cache run, which used all of `tests/test_feed.py`.
- Escaping disabled in page.py (`e = str`) fails `test_landing_page_lists_the_feed_and_escapes_everything`.
- `noindex` changed to `index` fails the same test.
- `preload="none"` removed from the audio element fails the same test.
- The Pocket Casts link changed to `pktc://<bare>` fails the same test.
- `index.html` removed from the prune keep-set fails `test_prune_keeps_the_page_and_a_prefix_moves_it` and one more test.
- The dry-run check replaced by `if False` fails `test_dry_run_reports_a_missing_page_but_does_not_diff_an_existing_one`.
- Dropping `Cache-Control: no-cache` from the page PUT fails many tests, but the mutation was crude. It turned the header tuple into a bare string, so rclone received garbled arguments. It is not a clean demonstration of the no-cache assertion in `test_enclosures_upload_straight_from_episodes_and_feed_has_no_cache`.
