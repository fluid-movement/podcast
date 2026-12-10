---
type: finding
title: Test timing
description: '`uv run pytest` took 66-71 s here.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
---

`tests/test_feed_stateful.py` alone takes about 31-40 s, and it took 31 s on the stashed baseline, so the overrun predates this change. My tests add about 1 s.
