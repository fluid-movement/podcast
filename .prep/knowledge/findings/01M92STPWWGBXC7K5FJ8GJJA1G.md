---
type: finding
title: Tests and tools
description: '`rclone` is not installed on this machine, so `test_publish_to_local_rclone_destination` (a real rclone run against a local directory) is skipped here.'
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
---

Ordering and arguments are covered by a stubbed `subprocess.run`. `ffmpeg` and `ffprobe` are installed; tests stub `probe_duration`.
