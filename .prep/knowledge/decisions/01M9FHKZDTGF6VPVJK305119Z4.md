---
type: decision
title: Check and status report a missing model through check_lesson
description: '`check_lesson` adds a "tts engine: ..." problem when the engine identity is unavailable.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/project.py
---

`plan()` raises the `FormatError` and `lesson_status` already catches it, so `status` and `check` report the problem and exit normally.
