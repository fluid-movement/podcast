---
type: decision
title: Upload headers and prune
description: 'The page is PUT with `always=True`, `Cache-Control: no-cache` and `Content-Type: text/html; charset=utf-8`.'
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
scope:
  - src/podcasts/publish.py
---

The content type is explicit so a store does not guess it. It goes after feed.xml, and `index.html` is in the prune keep-set. The interim empty feed of a first publish gets no page.
