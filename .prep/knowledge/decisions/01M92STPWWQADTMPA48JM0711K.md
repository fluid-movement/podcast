---
type: decision
title: Setup is checked before anything is built
description: '`publish` checks `remote`, `base_url` and rclone on PATH before building.'
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - src/podcasts/feed.py `require_upload_setup`
  - src/podcasts/cli.py
---

A bad setup therefore gives a clear error that points at the README and leaves no half-built `site/`. `feed` needs only `base_url`, because enclosure URLs are absolute.
