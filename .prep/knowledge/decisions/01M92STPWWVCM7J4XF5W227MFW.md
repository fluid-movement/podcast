---
type: decision
title: Pillow added for the cover
description: The installed ffmpeg has no `drawtext` filter, so the cover cannot be made with it.
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - pyproject.toml
  - src/podcasts/feed.py
---

Pillow (`ImageFont.load_default(size=...)`) draws the title with no font file to locate. The cover is a 1500x1500 PNG: dark background, wrapped white title, accent bar. Duration comes from ffprobe, so mutagen was not added.
