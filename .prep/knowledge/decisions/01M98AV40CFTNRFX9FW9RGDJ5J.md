---
type: decision
title: Per-object rclone commands
description: '`lsjson -R --files-only`, `cat feed.xml`, `copyto <src> <dest>` per object and `deletefile` per key.'
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
scope:
  - src/podcasts/remote.py
---

Failure injection can then match operation plus target object and skip exactly that step. The feed PUT adds `--header-upload "Cache-Control: no-cache"` and `--ignore-times`. `deletefile` exit 4 (already gone) is tolerated.
