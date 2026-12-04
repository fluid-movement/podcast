---
title: Generate spoken scripts from notes with headless Claude
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M90RK5TQVQ38H295Y17QAC8V
---

`podcast script <file>` writes <name>.script.md by running `claude -p` with prompts/script_writer.md as system prompt, no tools, the notes and frontmatter brief on stdin. Output is validated against the script format and retried once with the problems listed. The script records the notes hash so status can flag it as outdated; an existing script is never overwritten without --force (scripts may be hand-edited).

## Open questions
