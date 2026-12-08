---
type: decision
title: Page is rendered from the feed bytes
description: '`page.render(feed_xml: bytes)` parses the XML that publish just built and reads nothing else, so page and feed cannot disagree.'
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
scope:
  - src/podcasts/page.py
  - src/podcasts/publish.py
---

Items stay in feed order, which is newest first. A kept live item without a local MP3 appears because it is in the feed.
