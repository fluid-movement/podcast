---
type: decision
title: Where the notices appear
description: '- `status` text prints one notice line at the end.'
date: "2026-12-07"
issue: 01M982A22F1WVHSEDP530CAQKQ
---

- `status --json` keeps its plain list shape for the Go TUI, so it has no notice.
- `check` puts the notice and the unpinned `script.model` into `_warnings`. A missing pin is a warning, not a failure, because the repo's `podcast.yaml` has `model: null`. I did not edit `podcast.yaml`.
