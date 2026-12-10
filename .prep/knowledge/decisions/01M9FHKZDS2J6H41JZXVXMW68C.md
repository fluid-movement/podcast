---
type: decision
title: Preview takes the lock
description: '`preview_voice` computes the key with `chunk_key(engine.identity(), ...)`.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/render.py
---

A cache hit returns without the lock. A miss calls `jobs.acquire`, then synthesizes, then calls `release`. `RenderBusy` becomes a RuntimeError saying a render is running and naming its lessons. Holding the lock during a preview also stops a render from starting a second model.
