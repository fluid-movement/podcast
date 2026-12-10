---
type: decision
title: Chunk events carry `committed` next to `index`
description: '`index` stays the chunk''s position (the retry event also uses it).'
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
scope:
  - src/podcasts/render.py
  - src/podcasts/jobs.py
  - tui/progress.go
---

`committed` is the number of chunks of the lesson in the cache, cached ones included. `jobs` reports `done = max(done, committed)`, so it never goes down when chunks finish out of order. A log without `committed` falls back to counting chunk events. The `jobs --json` keys are unchanged.
