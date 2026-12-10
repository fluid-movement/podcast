---
type: decision
title: Truncation detector
description: '`ends_voiced` compares the RMS of the last 35 ms of the raw output with the peak frame RMS, at -30 dB (floor 0.002).'
date: "2026-12-10"
issue: 01M9FCTBZ0RVP2NYR40VZ2XTBK
scope:
  - src/podcasts/audio.py
  - src/podcasts/render.py
---

-30 dB roughly matches the absolute 0.01 against a 0.3 peak used in the diagnosis. It looks at the raw audio before trimming, because trimming would hide the cut-off. A natural decay or trailing silence passes.
