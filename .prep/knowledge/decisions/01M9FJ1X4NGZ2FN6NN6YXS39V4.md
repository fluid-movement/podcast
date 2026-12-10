---
type: decision
title: SIGTERM while waiting removes the registration and exits
description: A `leave` handler is installed before acquire, calls `leave_queue()` and exits with 128+signum.
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/cli.py
  - src/podcasts/jobs.py
---

After acquire the existing `on_term` takes over. acquire also unlinks its registration in a `finally`.
