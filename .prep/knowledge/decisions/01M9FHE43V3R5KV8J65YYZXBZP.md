---
type: decision
title: ETA is the wall-clock rate over the window of computed chunks
description: '`rate = (time of last computed chunk - work start) / computed chunks`.'
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
scope:
  - src/podcasts/jobs.py
---

The work start is the time of the last `lesson_start` or `chunk` event before the first computed chunk, not of a log line. ETA is `(total - done) * rate`. It resets per lesson, which is the active lesson only, and it is None until one chunk was computed. Checks and retries sit inside the window, so they count. Cached chunks interleaved with computed ones add almost no time, and the rate treats the remaining chunks as all computed.
