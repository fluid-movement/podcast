---
type: decision
title: Queue folder sits beside the lock file
description: '`queue_dir()` is `lock_path().parent / "queue"`.'
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
scope:
  - src/podcasts/jobs.py
---

That is ~/.cache/podcast/queue by default, and the existing PODCAST_RENDER_LOCK override (the test fixture) moves the queue with it, so tests never touch the real one.
