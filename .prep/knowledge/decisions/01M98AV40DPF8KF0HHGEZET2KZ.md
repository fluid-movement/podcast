---
type: decision
title: Checks
description: Publish refuses on any `check_lesson` problem of any lesson (this includes the publish block and R2 keys), on duplicate or missing ids, and on a failing lsjson.
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
scope:
  - src/podcasts/publish.py
---

The setup check (remote, base_url, rclone, R2 keys) runs before the lock and before anything is built.
