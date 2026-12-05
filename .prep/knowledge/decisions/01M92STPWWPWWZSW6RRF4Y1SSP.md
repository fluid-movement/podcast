---
type: decision
title: Upload is two plain rclone calls, with no deletes
description: '`rclone copy site <remote> --checksum --exclude feed.xml --exclude .published.json`, then `rclone copyto site/feed.xml <remote>/feed.xml --checksum`.'
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - src/podcasts/feed.py `upload`
---

Unchanged files are skipped by checksum, and feed.xml goes last, so the feed never points at a missing file. I did not use `sync`, because it would delete other things in a shared bucket and would break the still-cached old feed for a moment. The cost is that superseded MP3s stay in the bucket; the README says so.
