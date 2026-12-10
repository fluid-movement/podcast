---
type: decision
title: try_acquire refuses while a render runs or any waiter is queued
description: '`try_acquire(lessons)` raises `RenderBusy` (class restored in jobs.py) naming the holder''s lessons, or the waiters'' lessons if the lock is momentarily free but renders wait.'
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/jobs.py
  - src/podcasts/render.py
---

It never registers in the queue, so a preview cannot jump it. It keeps the 3-try retry for a status probe. `acquire` still queues; only `preview_voice` uses `try_acquire`.
