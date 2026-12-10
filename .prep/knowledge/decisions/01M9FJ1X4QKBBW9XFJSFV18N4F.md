---
type: decision
title: TUI
description: '- The busy guard and `busyMsg` are removed.'
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - tui/main.go
  - tui/jobs.go
---

- Lessons of waiting rows get the "waiting" badge.
- The panel lists "waiting: <lessons>".
- `x` can cancel when only a waiting render exists.
- The TUI follows its new render once a running job appears whose id differs from the one known at start (the existing `matchPending` logic, unchanged).
