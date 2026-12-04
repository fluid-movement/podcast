---
type: decision
title: Spoken scripts are written by Claude via claude -p; notes and scripts are separate files
description: Text written for reading makes poor audio, so the pipeline turns notes (.md) into a spoken script (.script.md) with an LLM, then renders the script. Claude Code headless (claude -p, no tools, prompts/script_writer.md as system prompt) was chosen as the best available writer using the user's subscription; audio stays fully local. Scripts are saved and may be hand-edited, so they are never overwritten without --force.
date: "2026-12-04"
scope:
  - '**'
---


