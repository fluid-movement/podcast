---
type: decision
title: TUI publish calls have timeouts; the dry-run skips ffprobe
description: 'A stuck rclone must not hang the TUI: publish runs with a 30-minute timeout and the unpublished-changes dry-run with 60s, degrading to ''unpublished changes unknown''. The dry-run runs after every job, refresh and publish, so it only hashes MP3s and never probes durations.'
date: "2026-12-07"
issue: 01M97TEVH9158MN1DFBTHRRQ25
---


