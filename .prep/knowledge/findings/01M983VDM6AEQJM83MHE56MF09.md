---
type: finding
title: Fixtures were updated for ids
description: Every test fixture and `tui/real_cli_test.go` now writes an `id`.
date: "2026-12-07"
issue: 01M982A22F1WVHSEDP530CAQKQ
---

The old collision, legacy-hash and migrate-on-read tests in `tests/test_feed.py` were removed or rewritten, since that behaviour is gone.
