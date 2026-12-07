---
type: decision
title: R2 credentials live in a gitignored .env in the repo
description: User does not want project setup in a global config (~/.config/rclone/rclone.conf). R2_ACCOUNT_ID, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY go in .env at the repo root (gitignored, .env.example committed); podcast publish passes them to rclone itself (env vars or an on-the-fly remote), so no rclone config is needed. Non-secret settings (bucket, base_url) stay in podcast.yaml.
date: "2026-12-07"
scope:
  - src/podcasts/feed.py
---


