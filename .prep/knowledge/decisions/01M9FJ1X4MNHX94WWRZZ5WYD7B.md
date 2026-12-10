---
type: decision
title: RenderBusy removed
description: 'Nothing refuses a render any more, so the class and the "render running: ..." error are gone.'
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/jobs.py
  - src/podcasts/cli.py
---

The old refusal test is replaced by the three queue tests.
