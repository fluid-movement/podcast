---
type: decision
title: TUI
description: '- The jobs view `J` is gone, along with the per-lesson busy check, attach and the ownJobs map.'
date: "2026-12-07"
issue: 01M982A266H7YWNTN7SNKNSZQA
scope:
  - tui/*.go
---

- Key `a` opens the render panel, which shows a progress bar, the current lesson and section, the ETA, the log tail and `x` to cancel.
- Cancelling a render this session did not start asks y/n. "Own" means the running render's id differs from the id listed before this session started one.
- The other lessons in a running render get the badge "waiting" instead of "queued".
- On render end the TUI refreshes status and shows the render's error, if any.
- Footer hints are updated.
