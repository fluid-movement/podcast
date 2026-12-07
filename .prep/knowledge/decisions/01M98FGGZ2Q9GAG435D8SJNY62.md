---
type: decision
title: The publish target comes from .env (R2_S3_URL, R2_PUBLIC_URL); podcast.yaml has only an optional prefix
description: 'User decision 2026-12-07: account-specific values (account id, bucket, public URL) must not be in the tracked podcast.yaml. The S3 API URL carries account id and bucket, so .env holds R2_S3_URL and R2_PUBLIC_URL with the two keys; R2_ACCOUNT_ID, publish.remote and publish.base_url go away, and so does user-configured rclone remote or local folder support.'
date: "2026-12-07"
issue: 01M98FGGQTP136T4N5NZKZHTFZ
scope:
  - src/podcasts/pubsettings.py
supersedes:
  - 01M97TXQQE76C8S9P90XWNWA5P
---


