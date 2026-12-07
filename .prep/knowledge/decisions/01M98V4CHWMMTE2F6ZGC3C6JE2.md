---
type: decision
title: Carried-over live items keep their chapters tag and object
description: '`LiveItem` has a `chapters_key`, and `LiveFeed.keys()` includes it.'
date: "2026-12-07"
issue: 01M98TYR2GZYNK3SAD11ZZMVC5
scope:
  - src/podcasts/feed.py
  - src/podcasts/publish.py
---

The feed-key collection in `publish()` also scans every item's chapters tag. Chapters objects are therefore retired and pruned with the usual grace period, and never pruned while referenced.
