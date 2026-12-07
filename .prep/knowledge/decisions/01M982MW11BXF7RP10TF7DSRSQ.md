---
type: decision
title: Exit code 2 became 1
description: The invariant says exit 1.
date: "2026-12-07"
issue: 01M982A1YVW66PYA62W8A6K42W
scope:
  - src/podcasts/cli.py
  - tests/test_feed.py
---

`_load`, `_feed_config` and `config` used exit 2 for FormatError, so they now raise and the decorator exits 1. I changed the one existing assertion (test_feed.py, bad podcast.yaml gives exit 2) to 1. Click's own usage errors (bad arguments) still exit 2.
