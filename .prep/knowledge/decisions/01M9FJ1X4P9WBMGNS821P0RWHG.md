---
type: decision
title: Cancel order and signalling
description: '`cancel_render` SIGTERMs all waiters and waits until none is live (SIGKILL after the deadline).'
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/jobs.py
---

Then it stops the holder. It repeats up to 5 times, so a waiter that grabs the lock as the holder dies is also stopped. Signals go to the process group when the target leads its own session, otherwise to the pid alone (inline renders).
