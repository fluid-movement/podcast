---
type: decision
title: Chunk key is today's formula plus language, with defaults normalised
description: '`sha(model, wav bytes, ref_text, text, str(float temperature), str(int seed), language)`.'
date: "2026-12-07"
issue: 01M982A20MSNKM025P36WPDJ20
scope:
  - src/podcasts/plan.py
---

Temperature and seed fall back to the synthesis defaults (0.8, 7), so an absent setting and an explicit default give the same key. This matches today's keys when podcast.yaml sets both explicitly. The prototype was gone, so I did not re-check it against the 100 cached chunks.
