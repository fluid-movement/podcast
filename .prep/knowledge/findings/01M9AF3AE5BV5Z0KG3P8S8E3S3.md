---
type: finding
title: New assertions and the mutations they catch
description: '- The index.html PUT must carry `Content-Type: text/html; charset=utf-8`.'
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
---

The assertion is in `test_enclosures_upload_straight_from_episodes_and_feed_has_no_cache`, on the page put. With the header removed from the put in `src/podcasts/publish.py`, that test fails.
- The page must show the author. The assertion `<p class="by">Me</p>` is in `test_landing_page_lists_the_feed_and_escapes_everything`. With `if author:` changed to `if False:` in `src/podcasts/page.py`, that test fails.
- Both sources were restored after each mutation, and the two tests pass again.
