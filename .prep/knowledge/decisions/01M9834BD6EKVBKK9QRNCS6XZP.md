---
type: decision
title: '`_encode` signature changed to `(wav, out, chapters, total, plan)`'
description: It writes no title/artist/album/genre/track tags.
date: "2026-12-07"
issue: 01M982A20MSNKM025P36WPDJ20
scope:
  - src/podcasts/render.py
  - tests/fake_podcast.py
---

Chapters stay. Test stubs that take `(wav, out, *a, **k)` keep working.
