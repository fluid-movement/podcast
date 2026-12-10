---
type: decision
title: Registration is written under a .tmp name, then renamed to <time_ns>-<pid>.json
description: The waiter takes its flock and writes its record while the file is still `.tmp`, then renames it.
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/jobs.py
---

Readers (cancel, jobs) therefore never see an empty record. The flock survives the rename. A file whose flock is free is stale and is deleted by `waiters()`.
