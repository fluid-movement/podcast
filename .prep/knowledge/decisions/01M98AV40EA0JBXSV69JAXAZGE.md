---
type: decision
title: TUI
description: '`Runner.Publish(remove bool)` passes `--remove`.'
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
scope:
  - tui/main.go
  - tui/cli.go
---

The `p` key asks y/n when the cached dry run lists removals, naming the episodes, and only then publishes with `--remove`. `Count()` counts channel changes once. A refusal in the CLI still lists the episodes if the cache was stale.
