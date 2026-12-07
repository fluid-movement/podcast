---
title: Clean errors for every --json command, typed config, Go test against the real CLI
kind: code
parent: 01M982A1X0HPS1XXQ6FJ1265SW
---

Every machine-readable command must fail cleanly. Today several `--json` commands still print Python tracebacks on bad input (broken script frontmatter, podcast.yaml without a `tts` block or not a mapping, `jobs --json` outside a project), and the Go TUI is tested only against a hand-written shell fake, so drift between the real CLI and what the TUI expects is never caught.

- Invariant: every `podcast ... --json` command, on any error, prints exactly one JSON object `{"error": "<message>"}` on stdout and exits 1; never a traceback. Without `--json`, errors are one clean line on stderr, exit 1.
- podcast.yaml is loaded and validated once into a typed config object; invalid config gives a clear message naming the key, never KeyError/AttributeError later.
- At least one Go test runs the real CLI (via tests/fake_podcast.py, which fakes renders) instead of the shell fake, for the commands the TUI uses (status, jobs, publish --dry-run, check).

## Open questions
