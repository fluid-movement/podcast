---
type: decision
title: pubDate state in `site/.published.json`
description: The state file lives under the gitignored `site/` and is excluded from the rclone upload.
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - src/podcasts/feed.py
---

It is not under `build/`, because `just clean` removes `build/`. Deleting `site/` resets the dates. Episodes that are new in one build get consecutive seconds ordered by series and episode number, so apps list a new batch in listening order.
