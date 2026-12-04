---
title: 'Agent skill: plan a lesson series and write lesson notes'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M90RK5TQVQ38H295Y17QAC8V
---

A Claude Code skill shipped in skills/podcast-lesson, installed with `podcast install-skill` (symlink into ~/.claude/skills). Given a topic, it asks what the user already knows, writes a series plan (lessons/<series>/README.md) and lesson notes files in the expected frontmatter format, validates them with `podcast check`, and can start `podcast render` in the background. It uses prompts/script_writer.md as the single source for script style when asked to write a script directly.

## Open questions
