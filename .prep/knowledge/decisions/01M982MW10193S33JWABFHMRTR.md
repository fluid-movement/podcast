---
type: decision
title: One decorator on all commands, not just --json ones
description: '`_clean_errors` is applied to all 14 commands.'
date: "2026-12-07"
issue: 01M982A1YVW66PYA62W8A6K42W
scope:
  - src/podcasts/cli.py
---

It reads `as_json` from kwargs, so non-JSON commands get the one-line stderr form. It re-raises `typer.Exit`, `Abort`, `KeyboardInterrupt` and `SystemExit`. FormatError, OSError and FeedError show their own message; any other exception shows `ExceptionType: message`.
