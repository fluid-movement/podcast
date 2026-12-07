---
type: decision
title: Dry run
description: '`publish --dry-run --json` returns `{published, new[{guid,title}], changed[{guid,title,fields}], removed[{guid,title}], feed[...]}`.'
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
scope:
  - src/podcasts/publish.py
  - src/podcasts/cli.py
  - tui/
---

`fields` names audio, title, description or episode. `feed` names changed channel fields (cover, title, description, author, language), because a cover change belongs to no item. It uses the same inspection code as publish, so "nothing unpublished after publish" holds by construction. It runs no ffprobe and takes no lock.

Offline is detected from rclone's stderr (no such host, dial tcp, timeout and similar). The error is `offline: ...` and the CLI prints it as an ordinary `{"error": ...}`. The TUI header shows "offline: unpublished changes unknown". The dry-run listing uses short rclone timeouts.
