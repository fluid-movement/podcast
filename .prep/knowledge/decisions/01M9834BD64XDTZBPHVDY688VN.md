---
type: decision
title: Status and feed
description: 'The state names are unchanged: done iff the MP3 for the current plan exists, otherwise audio-outdated if any other MP3 of the lesson exists, otherwise needs-audio.'
date: "2026-12-07"
issue: 01M982A20MSNKM025P36WPDJ20
scope:
  - src/podcasts/project.py
  - src/podcasts/feed.py
  - src/podcasts/cli.py
---

A script that cannot be planned (format problems, missing voice) gives no plan. Such a lesson is audio-outdated or needs-audio, and `problems` explains why. `status --json` gains `chunks_to_synthesize` (int or null) and `reencode_only` (bool or null). Both are null when the lesson is done or unplannable. The text `status` prints `[N chunks to synthesize]` or `[re-encode only]`. The feed uses `status["audio"]`, which is the current-plan MP3 or else the newest other one, so outdated lessons stay in the feed. `config --json` `paths.audio` is null when no plan exists. The legacy notes_hash migration no longer touches any stamp.
