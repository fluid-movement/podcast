---
type: decision
title: ProjectConfig / load_config
description: '`load_config(root)` requires a mapping, a `tts` mapping with a string `tts.model`, and mappings for any of tts/check/audio/script/publish that are present.'
date: "2026-12-07"
issue: 01M982A1YVW66PYA62W8A6K42W
scope:
  - src/podcasts/project.py
  - src/podcasts/jobs.py
  - src/podcasts/render.py
---

Every error is a FormatError naming the key. `Lesson.load`, `_feed_config`, `jobs_dir` and `preview_voice` all use it; the raw dict is `.data`, so `Lesson.config` and the feed code are unchanged. `Lesson.load` also rejects a lesson-frontmatter `tts`, `check` or `audio` that is not a mapping, because that would otherwise raise AttributeError in `check_lesson`.
