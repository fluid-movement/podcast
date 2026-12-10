---
type: decision
title: '`queued` event and message'
description: Waiting prints "waiting for the running render (...)" to stderr.
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/cli.py
---

With --progress-json it also prints `{"event":"queued","lessons":[...],"running":[...]}` on stdout. It is not written to render.log, because the waiter does not own the log until it holds the lock.
