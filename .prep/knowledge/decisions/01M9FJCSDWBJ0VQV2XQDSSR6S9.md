---
type: decision
title: Log line order is kept
description: '`render_chunks` takes an `on_start` callback so `render_lesson` still logs `chunk i/n [section]` before a chunk''s first try.'
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/render.py
---

test_jobs.py asserts on that line.
