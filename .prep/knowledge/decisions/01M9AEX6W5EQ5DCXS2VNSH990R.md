---
type: decision
title: Page content
description: The page has inline CSS (system fonts, `prefers-color-scheme`), no script, and escapes every text and attribute value with `html.escape`.
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
scope:
  - src/podcasts/page.py
---

Date and duration come from `pubDate` (UTC date) and `itunes:duration`. `lang` is the feed's `<language>`. The Overcast link URL-encodes the feed URL fully.
