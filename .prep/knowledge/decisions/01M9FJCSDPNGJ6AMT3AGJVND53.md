---
type: decision
title: max_batch 1 renders chunk by chunk in plan order
description: With `max_batch` 1 each chunk goes through all its tries before the next chunk starts (a "wave" per chunk).
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/render.py
---

Pooling failed chunks into later rounds would reorder the `chunk` and `retry` progress events and the log lines, and the existing tests in test_machine_interface.py and test_jobs.py pin that order. Outcomes are the same either way. With `max_batch` above 1 all missing chunks form one wave: sorted by length, batched, and failures pooled into the next round.
