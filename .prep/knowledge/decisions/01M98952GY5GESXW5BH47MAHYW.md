---
type: decision
title: Id and script content
description: The id is the notes' existing `id`, else `suggested_id` (series-slug + file-slug).
date: "2026-12-07"
issue: 01M982A248F5FWYZDGNT5VKTNV
scope:
  - scripts/migrate_once.py
---

The `id:` line is inserted right after the opening `---`. Duplicate or invalid ids, or an unloadable lesson, block `--apply` (exit 1, nothing written). A matched script is rewritten to exactly `{id, inputs, body_sha}`, with the body bytes unchanged. `notes_hash` is dropped.
