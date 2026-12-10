---
type: decision
title: '`assemble` takes the sample rate from the first chunk'
description: This is the same as before, except that a pause before the first chunk now uses that rate and not 24000.
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
scope:
  - src/podcasts/render.py
---

A plan always starts with a chapter and speech, so this has no effect today. `Progress.Done` in tui/progress.go (test-only code) follows `Committed` and stays at its high-water mark.
