---
type: decision
title: Retries within a round keep the cap factor in the batch key
description: '`Settings.cap_factor` is one value per `synthesize` call.'
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/render.py
---

A round therefore sorts by `(cap_factor, length)` and never mixes chunks with different caps in one batch. In the first round every chunk has cap factor 1, so batches are purely length-sorted.
