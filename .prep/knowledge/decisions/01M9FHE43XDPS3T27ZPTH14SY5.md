---
type: decision
title: '`empty_tmp(root)` runs in `cli.render` right after `acquire`'
description: It empties the cache/tmp of the first lesson's project root, the same root `RenderLog` uses.
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
scope:
  - src/podcasts/jobs.py
  - src/podcasts/cli.py
---

`render_lesson` still creates it again if it is missing.
