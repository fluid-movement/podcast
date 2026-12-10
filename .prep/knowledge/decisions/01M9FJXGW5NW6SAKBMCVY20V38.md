---
type: decision
title: Output
description: The table goes to the real stdout, and model-loading noise goes to stderr through `_stdout_to_stderr`, as in `preview`.
date: "2026-12-10"
issue: 01M9FGY5K02ZCRSNSPA5HMXFAV
scope:
  - src/podcasts/cli.py
---

Columns are batch, chunks, audio/s, synth s, check s, peak MB, cap hits and mean WER. Rows print as each setting finishes, through an `on_row` callback.
