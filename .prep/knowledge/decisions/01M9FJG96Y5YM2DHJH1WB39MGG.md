---
type: decision
title: Merge resolution keeps main's queue wiring and re-filters after `acquire`
description: I kept main's `queued` callback, the `leave` signal handler and `acquire(keys, on_queued=queued)`.
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/cli.py
---

The re-filter of `todo` runs right after `acquire` returns, so a queued render has finished waiting by then, which is when another render may have done the lesson. If the filtered list is empty, it calls `release()`, prints "everything is up to date" (to stderr with `--progress-json`) and returns. I dropped the old `RenderBusy` try/except from my side of the conflict, because `acquire` now waits in the queue and `cli.py` no longer references `RenderBusy`.
