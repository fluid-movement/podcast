---
type: decision
title: Publish settings are validated in `check_settings`
description: '`check_settings` now takes an optional `root` and calls `check_publish`.'
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - src/podcasts/project.py
  - src/podcasts/feed.py `check_publish`
---

The checks cover unknown keys, text types, a `base_url` starting with http(s) and an existing .png/.jpg `cover`. `podcast set --project publish.x=...` is therefore also guarded by the existing before/after check diff. The same problem repeats per lesson, like the existing numeric settings do. `remote` accepts any non-empty text, because a local path is a valid rclone destination (the real-rclone test uses one).
