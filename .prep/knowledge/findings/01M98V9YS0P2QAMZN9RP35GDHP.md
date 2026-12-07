---
type: finding
title: publish summary and dry run do not count chapter changes
description: 'First publish after the chapters feature added a podcast:chapters tag and uploaded the JSON, yet reported ''0 new, 0 updated'' and the dry run listed no changes: diff() compares only enclosure/title-style fields and dry-run skips ffprobe, so a chapters-only change is invisible in both. Harmless (publish still writes the right feed) but misleading.'
date: "2026-12-07"
issue: 01M98TYR2GZYNK3SAD11ZZMVC5
scope:
  - src/podcasts/publish.py
---


