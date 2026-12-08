---
type: decision
title: The publish target comes from .env as generic S3 keys (S3_URL, PUBLIC_URL, S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, optional S3_REGION)
description: Hosting moved from R2 to self-hosted Garage (user decision 2026-12-08), so publish speaks generic S3 (rclone provider Other) to any https host with a path-style bucket; podcast.yaml still has only an optional prefix. Old R2_* keys are not read; a set R2_* key yields a rename hint.
date: "2026-12-08"
issue: 01M9ADE7JFWEY0SYKYG56FN7K1
supersedes:
  - 01M98FGGZ2Q9GAG435D8SJNY62
---


