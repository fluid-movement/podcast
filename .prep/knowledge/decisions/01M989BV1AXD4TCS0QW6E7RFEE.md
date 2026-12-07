---
type: decision
title: Legacy comparisons strip migration-added fields
description: '`strip_added` removes the `id` line from notes before the whole-file legacy hash.'
date: "2026-12-07"
issue: 01M982A248F5FWYZDGNT5VKTNV
scope:
  - scripts/migrate_once.py
---

It removes `id`, `inputs` and `body_sha` from the script before the legacy render hash. The legacy hash functions are copied into the script. A script's `notes_hash` matches if it equals either the whole-notes hash or the body+keys hash (both generations existed). A script with no `notes_hash` counts as matched, as legacy status treated it as not stale.
