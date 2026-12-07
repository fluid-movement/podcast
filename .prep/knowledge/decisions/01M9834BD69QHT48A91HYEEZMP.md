---
type: decision
title: Render work files live in `cache/tmp`, and nothing writes to `build/`
description: Candidate try-wavs, full.wav, ffmetadata and the tmp MP3 go in `cache/tmp/`, a different directory from `episodes/`.
date: "2026-12-07"
issue: 01M982A20MSNKM025P36WPDJ20
scope:
  - src/podcasts/render.py
---

Each chunk writes its json first and renames its wav last, so a cached wav always has its json. `Lesson.build_dir`, `Lesson.out_path`, `render_hash` and `rendered.hash` are removed. `preview_voice` still uses `build/previews`. `cache/` was added to .gitignore.
