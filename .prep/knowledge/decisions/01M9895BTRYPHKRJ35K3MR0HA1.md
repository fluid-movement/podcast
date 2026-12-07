---
type: decision
title: Log format
description: '`cache/render.log` is rewritten at the start of each render, only after the lock is acquired, so a refused render leaves the holder''s log alone.'
date: "2026-12-07"
issue: 01M982A266H7YWNTN7SNKNSZQA
scope:
  - src/podcasts/jobs.py
---

Every line carries a timestamp `t`. It holds `render_start`, `log` lines, the existing events (`lesson_start`, `chunk`, `encoding`, `lesson_done`, `error`, `script_written`, `retry`) and `render_end`. `jobs --json` rebuilds all its numbers from this log, so an edit during a render never changes them. The ETA is computed from the timestamps of non-cached chunks.
