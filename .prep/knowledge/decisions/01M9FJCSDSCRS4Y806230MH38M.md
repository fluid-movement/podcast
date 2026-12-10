---
type: decision
title: Chunks are committed to the cache as soon as they are final
description: A chunk is written (json first, then wav) in the round where it passes, or after the last round if it never does.
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/render.py
---

A kill mid-lesson keeps the finished chunks, as before.
