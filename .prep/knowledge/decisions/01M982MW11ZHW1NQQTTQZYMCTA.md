---
type: decision
title: jobs_dir no longer swallows config errors
description: It used to fall back to `build` on any YAML error.
date: "2026-12-07"
issue: 01M982A1YVW66PYA62W8A6K42W
scope:
  - src/podcasts/jobs.py
---

It now uses `load_config`, so a broken podcast.yaml fails `jobs` with a clear message.
