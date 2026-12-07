---
type: decision
title: Publish prunes by prefix listing with a 7-day grace
description: 'Anything under the app-owned prefix that neither the current feed nor an unexpired retired entry references is deleted, which also cleans up leftovers of failed publishes. User decision: use a dedicated bucket/prefix. Design iteration 2026-12-07 rounds 1-3, .prep/local/design/podcast-foundation/ (proposal-r4.md, findings.md); user accepted all recommendations.'
date: "2026-12-07"
scope:
  - src/podcasts/**
supersedes:
  - 01M97T9004KCAC640DSJ9AC9CE
---


