---
type: decision
title: Missing `body_sha` or `inputs` count as unknown, not stale
description: '- A script with no `inputs` is never stale.'
date: "2026-12-07"
issue: 01M982A22F1WVHSEDP530CAQKQ
scope:
  - src/podcasts/project.py (`script_state`)
---

The old code treated a missing `notes_hash` the same way.
- A script with no `body_sha` is not flagged "hand-edited" in status.
- Neither case is rewritten on read. The migration step is meant to fill them in.
