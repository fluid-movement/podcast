---
title: 'CLI machine interface for the TUI: config, set, preview, progress events'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M90RK5TQVQ38H295Y17QAC8V
---

Commands the TUI needs so it never parses files: podcast config <file> --json prints effective settings with the source of each value (default or lesson); podcast set <file> key=value [...] edits lesson frontmatter (dotted keys for nested settings, values parsed as YAML, body untouched, result validated), --project edits podcast.yaml; podcast voice list --json; podcast preview <voice> [--text T] [--out file] renders a short sample with the current TTS settings and prints the WAV path; podcast render --progress-json emits JSON lines (lesson start, script written, chunk n of N with cached flag, retry with WER, encoding, done, error) so a front end can draw a progress bar.

## Open questions
