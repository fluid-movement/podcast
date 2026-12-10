---
type: decision
title: Atomic script write also covers `.prev`
description: Both the script and its `.prev` copy are written via `<name>.tmp` and a rename.
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - src/podcasts/scriptgen.py
---

The `.tmp` name does not end in `.script.md`, so nothing plans from a half-written file. The write happens inline in the render, which already generated missing scripts that way.
