---
type: decision
title: Duplicate chunk texts are rendered once
description: Duplicate chunk keys in a plan are rendered once, and `render_lesson` emits one `chunk` event per position.
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/render.py
---

`total` and `committed` still count positions.
