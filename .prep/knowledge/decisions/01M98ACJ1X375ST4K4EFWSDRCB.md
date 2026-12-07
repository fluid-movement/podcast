---
type: decision
title: Generated data is ephemeral during build-out; no backups
description: No backups needed; temporary artifacts may be deleted after verification
date: "2026-12-07"
scope:
  - '**'
---

The user stated on 2026-12-07 that all generated data is ephemeral while the system is being built: no backups before migrations or layout changes, and old/temporary artifacts (build/, superseded MP3 layouts, previews) may be deleted once a change is verified. Reason: the pipeline is still being created; everything can be regenerated.
