---
type: decision
title: Seed is `p.seed + round`
description: Seeds are nominal under batching, and the existing tests assert that a retry's seed is `seed + attempt`, so I kept that rule.
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/render.py
---

The seed does not change any chunk key when `max_batch` changes.
