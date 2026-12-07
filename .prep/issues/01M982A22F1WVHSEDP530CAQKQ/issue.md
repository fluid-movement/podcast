---
title: Required lesson id, script inputs hash, protected hand edits, read-only status
kind: code
parent: 01M982A1X0HPS1XXQ6FJ1265SW
depends_on:
  - 01M982A20MSNKM025P36WPDJ20
---

A lesson's identity must survive renames, series moves and editor saves, and script staleness must be exact without risking the user's hand edits or paid regenerations.

Target (decisions "Lesson identity is a required frontmatter id", "Scripts: stale only when Claude's input changes"):
- Notes require a frontmatter `id` (readable slug, e.g. `elasticsearch-01-how-search-works`). check/script/render refuse a lesson without one and print the exact `id: <suggested-slug>` line to paste. The CLI never writes notes (only the one-off migration does). The agent skill (skills/podcast-lesson) writes the id when it creates notes.
- The id is the feed GUID and names the MP3 (`episodes/<id>.<plan12>.mp3`) and the bucket object. `podcast check` reports duplicate ids naming both notes files; that replaces the path-collision checks (`lesson_collisions`), which go away.
- Script frontmatter is app-owned: `{id, inputs, body_sha}`. Notes and script pair by id (file-stem fallback only when no script carries the id), so renaming or moving notes keeps its script.
- `inputs = sha(notes body, lesson prompt key, audience, length)`; title, series and episode number are not inputs (they are also removed from the script brief sent to Claude). Script is stale iff inputs differ.
- Regenerating a script whose body differs from body_sha refuses without `--force`, and with --force keeps the old file as `<name>.script.md.prev`. Status shows "hand-edited".
- Prompt-file or model changes do not stale scripts: status/check show one project notice ("N scripts written with an older prompt or model"). `script.model` must be pinned in podcast.yaml (check reports it unset).
- Status never writes any file (the legacy migrate-on-read goes away).

## Open questions
