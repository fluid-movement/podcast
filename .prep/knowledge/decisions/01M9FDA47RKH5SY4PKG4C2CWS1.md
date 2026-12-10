---
type: decision
title: Fades and the shared finish step
description: '`apply_fades` uses a raised cosine, 10 ms in and 40 ms out.'
date: "2026-12-10"
issue: 01M9FCTBZ0RVP2NYR40VZ2XTBK
scope:
  - src/podcasts/audio.py
  - src/podcasts/render.py
---

`finish_chunk = apply_fades(trim_silence(...))` is used by both `render_chunk` and `preview_voice`.
