---
type: decision
title: Peak memory
description: 'It is `ru_maxrss` of the process: bytes on macOS, KB elsewhere.'
date: "2026-12-10"
issue: 01M9FGY5K02ZCRSNSPA5HMXFAV
scope:
  - src/podcasts/render.py
---

The peak only grows within a process, so sizes run in ascending order (1, 2, 4, 8) and a later row's value includes the earlier ones. The README says so. `bench_lesson` takes an injectable `peak_memory` function.
