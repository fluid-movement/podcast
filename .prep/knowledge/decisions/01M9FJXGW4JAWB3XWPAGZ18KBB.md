---
type: decision
title: Refuses like preview, without queueing
description: Bench takes the lock with `jobs.try_acquire([f"bench {lesson.key}"])`, as the brief asked, and releases it in a `finally`.
date: "2026-12-10"
issue: 01M9FGY5K02ZCRSNSPA5HMXFAV
scope:
  - src/podcasts/render.py
---

`RenderBusy` becomes a `RuntimeError` reading "a render is running (...); bench needs the TTS model, try it when the render has finished". The CLI prints it as `error: ...` and exits 1. Waiting renders also count as busy, as with preview.
