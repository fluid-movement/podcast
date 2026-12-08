---
type: decision
title: Existing tests adjusted
description: 'Because the page is a new bucket object and a new rclone call: - Expected file sets, rclone call sequences and the last call of the S3 fake test now include `index.html`.'
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
scope:
  - tests/test_feed.py
  - tests/test_feed_stateful.py
---

- The stateful `FAILURES` list gained `("copyto", "index.html", 0)`, so there are now 8 failure steps instead of 7.
- The stateful invariant also asserts the live `index.html` equals `page.render(feed.xml)`.
