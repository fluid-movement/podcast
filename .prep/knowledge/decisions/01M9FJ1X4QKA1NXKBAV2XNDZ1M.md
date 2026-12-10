---
type: decision
title: '`jobs` shape'
description: 'Each waiting render is one extra row with the same keys as a normal job: `state` "waiting", `id` "queued-<file stem>", `lessons`, `lesson` null.'
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/cli.py
  - src/podcasts/jobs.py
  - tui/jobs.go
---

Order: the running job first, then waiters. If nothing runs, waiters come before the last finished job.
