---
type: decision
title: Events, lock and `lessons` use `lesson.key` (the frontmatter id)
description: '`render` already refuses lessons without an id or with a duplicate one before it takes the lock, so the id is always available.'
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
scope:
  - src/podcasts/cli.py
  - src/podcasts/render.py
  - tui/**
---

The `[slug]` prefix in log message text is unchanged. The TUI keys its badges by the `id` field that `podcast status --json` already emits, and `slugOf` is gone.
