---
type: finding
title: Tests I added cannot reach real `claude`, TTS or Whisper
description: I grepped tests/test_batch_render.py.
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
---

The render tests use the fake engine, and `_use_fake_render` replaces Whisper, `word_error_rate` and the encode step. The crash test replaces `scriptgen.shutil.which` and `scriptgen.subprocess.run`.
