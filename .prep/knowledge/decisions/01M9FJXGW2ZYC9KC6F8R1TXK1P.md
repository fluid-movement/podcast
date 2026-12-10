---
type: decision
title: bench reuses render_chunks through optional overrides
description: '`render_chunks` gained optional `stats`, `max_batch` and `retries` arguments.'
date: "2026-12-10"
issue: 01M9FGY5K02ZCRSNSPA5HMXFAV
scope:
  - src/podcasts/render.py
---

The batch rounds and the Whisper and clean-end check are the same code a render uses, so bench cannot drift from it. `stats` accumulates synth seconds, check seconds, audio seconds, cap hits and a WER per try. Without those arguments, behavior is unchanged.
