---
type: finding
title: Stale lesson-lock takeover can race
description: 'Two renders starting at the same moment after a crash can both see the same stale lock; one may unlink the other''s fresh lock before creating its own. Needs a crashed job plus a simultaneous start; acquisition retries up to 5 times. Fix if it shows up: take over via atomic rename of the stale lock instead of unlink+create.'
date: "2026-12-04"
issue: 01M9180Q42T5P9PA087C9Q3HED
scope:
  - src/podcasts/jobs.py
---


