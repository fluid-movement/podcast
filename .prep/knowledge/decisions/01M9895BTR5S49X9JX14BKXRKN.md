---
type: decision
title: Lock file content and try-lock
description: The holder writes `{"pid","lessons"}` after taking the lock.
date: "2026-12-07"
issue: 01M982A266H7YWNTN7SNKNSZQA
scope:
  - src/podcasts/jobs.py
---

The lock file is never deleted, because removing a flock file is racy. `holder()` is a non-blocking try-lock. `acquire` retries three times, 0.1 s apart, so an instantaneous status probe cannot cause a spurious "render running". A read taken in the instant between a render taking the lock and writing its record could return a previous holder's record. I left that open.
