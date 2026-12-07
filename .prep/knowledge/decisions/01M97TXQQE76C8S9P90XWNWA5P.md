---
type: decision
title: A bare publish.remote name is an R2 bucket; local folders need ./ or an absolute path
description: Without keys there is no way to tell a bucket from a folder and still report missing R2 keys, so remotes without ':' that do not start with /, . or ~ go to the env-built podcastr2 remote (no underscore so RCLONE_CONFIG_ env names parse unambiguously). Explicit name:bucket remotes are unchanged.
date: "2026-12-07"
issue: 01M97TEK0F8NVHH33YEN7DKZV1
---


