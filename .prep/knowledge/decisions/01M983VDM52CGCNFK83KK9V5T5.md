---
type: decision
title: Checks, ids and the stale `--force` flag
description: '- Id validity is checked by `check_lesson`: lowercase letters, digits and single hyphens.'
date: "2026-12-07"
issue: 01M982A22F1WVHSEDP530CAQKQ
---

- The suggested id is `<series-slug>-<file-stem-slug>`.
- Duplicates are checked project-wide, and `id_error` is shared by script, render and feed.
- `lesson_collisions`, `collision_error`, `notes_hash`, `legacy_notes_hash`, `_migrate_notes_hash` and `SCRIPT_KEYS` are removed.
- The brief sent to Claude now has only audience, length, prompt and notes.
