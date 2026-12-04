---
title: Lesson and script file format, project config, status and check
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Lesson notes are markdown with YAML frontmatter (title, series, episode, voice, format, length, audience, prompt, pronounce, plus overrides of podcast.yaml). The spoken script is <name>.script.md next to the notes: ## sections become chapters (not spoken), blank-line paragraphs, [pause Ns] lines; no lists, code, tables, links or markup. podcast.yaml at the project root holds defaults; pronunciations.yaml holds spoken replacements. `podcast check <path>` reports format problems with line numbers; `podcast status [path] --json` reports per lesson: needs-script, script-outdated, needs-audio, audio-outdated or done, plus problems. These rules live only in the Python package.

## Open questions
