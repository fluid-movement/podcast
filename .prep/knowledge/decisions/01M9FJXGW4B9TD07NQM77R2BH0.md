---
type: decision
title: Which chunks bench uses
description: It takes the first 24 chunks in plan order (`p.chunks[:24]`).
date: "2026-12-10"
issue: 01M9FGY5K02ZCRSNSPA5HMXFAV
scope:
  - src/podcasts/render.py
---

`render_chunks` then removes duplicates and sorts them by length within each batch round.
