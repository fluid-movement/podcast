---
type: decision
title: 'Scripts: stale only when Claude''s input changes; hand edits are protected'
description: 'Script frontmatter is app-owned {id, inputs, body_sha}. inputs = sha(notes body, lesson prompt key, audience, length): title, series and episode number are NOT inputs (a title typo or renumber must not force a paid regeneration). Notes and script pair by id. Regenerating a script whose body differs from body_sha refuses without --force and keeps the old file as .prev. Prompt-file or model changes do not stale scripts: status shows one project notice; the script model is pinned in podcast.yaml. Legacy hashes are handled once by the migration script, never on read. Design iteration 2026-12-07 rounds 1-3, .prep/local/design/podcast-foundation/ (proposal-r4.md, findings.md); user accepted all recommendations.'
date: "2026-12-07"
scope:
  - src/podcasts/**
supersedes:
  - 01M97TV09E842WESTVFSTRF8WN
---


