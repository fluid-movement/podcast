---
type: decision
title: Verdicts first, then writes in a fixed order
description: '`compute()` only reads.'
date: "2026-12-07"
issue: 01M982A248F5FWYZDGNT5VKTNV
scope:
  - scripts/migrate_once.py
---

`apply()` then writes in this order: ids into notes, chunks, MP3s, scripts last. Rewriting a script changes the text the legacy MP3 stamp was hashed from, so scripts go last. A failure in an earlier step then leaves every verdict reproducible.
