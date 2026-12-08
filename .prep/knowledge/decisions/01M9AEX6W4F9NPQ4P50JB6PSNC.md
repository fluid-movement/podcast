---
type: decision
title: Dry run names the missing page "index.html"
description: '`diff()` adds `"index.html"` to the `feed` list when a live feed exists and `index.html` is not in the prefix listing.'
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
scope:
  - src/podcasts/publish.py diff()
---

An existing page is never diffed, because it is rewritten on every publish. The TUI joins channel change names generically, so it needs no change.
