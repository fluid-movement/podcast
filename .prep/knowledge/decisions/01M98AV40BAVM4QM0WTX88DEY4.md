---
type: decision
title: First publish puts an empty feed live before any audio
description: Read literally, step 2 makes an interrupted first publish unrepairable.
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
scope:
  - src/podcasts/publish.py
---

Audio is uploaded, feed.xml is not, and the retry sees "no feed.xml but episode objects" and refuses as "feed lost". The invariant "the next publish repairs leftovers" contradicts the "feed lost" rule here. On a first publish with something to upload, publish therefore uploads the cover, PUTs a feed with zero items, uploads the audio, then PUTs the full feed. This adds one PUT that is not in the brief. A genuinely lost feed still refuses.
