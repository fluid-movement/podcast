---
title: One machine-wide render lock with JSONL progress; single TUI render panel
kind: code
parent: 01M982A1X0HPS1XXQ6FJ1265SW
depends_on:
  - 01M982A22F1WVHSEDP530CAQKQ
---

Renders must be simple and safe: one at a time on this machine, cancellable, with correct progress, outliving the TUI.

Target (decision "One render at a time, machine-wide; progress in a JSONL log"):
- A machine-wide flock `~/.cache/podcast/render.lock` (path overridable for tests) holds the render's pid and lesson ids. A second `podcast render` is refused with "render running: <ids>". A killed render (even kill -9) releases the lock; finished chunks stay; a restart synthesizes only the missing ones.
- Render appends progress events as JSON lines to `cache/render.log` (the events cli.py already emits). `podcast jobs --json` reports from the lock + last log line and keeps its current JSON shape where the TUI uses it.
- `podcast cancel` acts only if a try-lock shows the lock held, then signals the render's process group (render runs in its own session); child processes (ffmpeg) die with it. No fork without exec while holding the lock.
- Job records, per-lesson locks, stale-lock takeover and queueing are removed.
- TUI: one render panel (progress bar, log tail, cancel) and list badges; the jobs view `J` and multi-job attach go. Footer hints updated.

## Open questions
