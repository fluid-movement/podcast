---
type: decision
title: TUI runs `podcast publish --json` as a plain command
description: '`Runner.Publish` uses the same `output()` helper as the other JSON commands.'
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - tui/cli.go
  - tui/main.go
---

The status line shows "published N episodes to <remote> feed: <url>" or "publish failed: <stderr>". `p` was free in list mode. The TUI does not build the feed.
