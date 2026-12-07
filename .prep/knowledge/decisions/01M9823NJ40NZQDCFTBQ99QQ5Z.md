---
type: decision
title: One render at a time, machine-wide; progress in a JSONL log
description: Two renders are never needed for correctness (content-addressed chunks, deterministic MP3 names); the real risk is two TTS models in memory. A machine-wide flock ~/.cache/podcast/render.lock holds pid + lesson ids; a second render is refused. Render appends progress events as JSON lines to cache/render.log; podcast jobs reads lock + last line (keeps its JSON shape for the TUI). Cancel only if a try-lock shows it held, then killpg the render's session group. Job records, per-lesson locks, stale-lock takeover and queueing are removed. Renders still outlive the TUI. Design iteration 2026-12-07 rounds 1-3, .prep/local/design/podcast-foundation/ (proposal-r4.md, findings.md); user accepted all recommendations.
date: "2026-12-07"
scope:
  - src/podcasts/**
supersedes:
  - 01M9180QAHYKHC5B64AKGN2686
---


