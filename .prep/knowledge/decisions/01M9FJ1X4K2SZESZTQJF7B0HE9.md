---
type: decision
title: A newcomer queues if older waiters exist, even when the lock is free
description: '`acquire` only tries the lock directly when `waiters()` is empty.'
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/jobs.py
---

Otherwise a new render could overtake the oldest waiter in the gap after the holder releases. The existing 3-try retry for a status probe is kept.
