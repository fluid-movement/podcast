---
type: finding
title: Test timing with real renders
description: A real render takes ~1 s to start (imports), so a "running" render with short fake sleeps finishes before a second process has even started.
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
---

The new tests hold the lock from the test process (`jobs_mod.acquire`) to stand in for the running render, except the cancel test, which uses a real render with PODCAST_FAKE_SLEEP=3. All of tests/test_jobs.py runs in about 8 s.
