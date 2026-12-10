---
type: decision
title: Re-filter keeps the lock acquisition on the original list
description: '`acquire` still gets all lesson keys.'
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/cli.py
---

After it succeeds, `todo` is filtered again. If it is empty, the lock is released and "everything is up to date" is printed. This is a small block between `acquire` and `empty_tmp`, so it should merge cleanly with the render-queue change.
