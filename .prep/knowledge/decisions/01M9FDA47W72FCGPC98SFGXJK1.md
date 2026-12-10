---
type: decision
title: Processing version in plan keys
description: '`CHUNK_PROCESSING = "2"` is appended to `chunk_key`.'
date: "2026-12-10"
issue: 01M9FCTBZ0RVP2NYR40VZ2XTBK
scope:
  - src/podcasts/plan.py
  - src/podcasts/render.py
---

The voice preview key includes it too, so old previews are not reused. Bump it whenever the processing in `finish_chunk` changes. Existing episodes become audio-outdated, as intended.
