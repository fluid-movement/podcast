---
type: decision
title: Format rules live only in the Python CLI; other front ends call it
description: The Go TUI and the agent skill must not parse lesson or script files themselves; they use podcast status --json, podcast check and podcast render, so the format rules cannot drift between implementations.
date: "2026-12-04"
scope:
  - '**'
---


