---
type: decision
title: Items and durations
description: Items for lessons with an MP3 are regenerated from the lesson (title, description, episode number).
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
scope:
  - src/podcasts/publish.py
---

The live pubDate is kept. The live itunes:duration is reused when the audio key is unchanged, so ffprobe runs only for new or changed audio. A live lesson without an MP3 keeps its live item element verbatim. Live items whose lesson is gone are listed and refuse the publish unless `--remove` is passed.
