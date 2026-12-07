---
type: decision
title: '`podcast script` regenerates stale scripts without `--force`'
description: The brief says regenerating a hand-edited script "refuses without --force".
date: "2026-12-07"
issue: 01M982A22F1WVHSEDP530CAQKQ
scope:
  - src/podcasts/cli.py
---

That is only reachable if `script` can regenerate without `--force`. The command now behaves like this:
- A missing script is written.
- A script whose inputs changed is regenerated. This refuses with exit 1 if the script is hand-edited, unless `--force` is given.
- An up-to-date script is skipped.
- `--force` rewrites any script and keeps the old file as `<name>.script.md.prev` (`.prev` is written whenever an existing file is overwritten).
- `render` is unchanged. It writes only missing scripts and logs a note for outdated ones.
