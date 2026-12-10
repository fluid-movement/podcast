---
type: decision
title: A cap hit counts as a failed try
description: Ranking is now `(hit_cap, over_wer, ...)`, so a capped take is never preferred over an uncapped one.
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/render.py
---

A kept capped take is stored with `clean_end: false` and logged as "still ends cut off".
