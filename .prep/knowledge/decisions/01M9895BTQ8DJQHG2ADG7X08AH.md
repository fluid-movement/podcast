---
type: decision
title: The render moves itself into its own session
description: '`podcast render` starts a copy of itself as a child with `start_new_session=True` and waits for it.'
date: "2026-12-07"
issue: 01M982A266H7YWNTN7SNKNSZQA
scope:
  - src/podcasts/cli.py
---

The child takes the lock, so killing the child (even kill -9) frees it. The waiting parent forwards INT and TERM to the child's process group and ignores HUP. It does not fork without exec, and it never holds the lock. If the process already leads its own session (the TUI uses Setsid), it renders directly. `PODCAST_RENDER_INLINE=1` also renders in the same process; tests/conftest.py sets it so in-process CliRunner tests still work, and the spawn tests unset it.
