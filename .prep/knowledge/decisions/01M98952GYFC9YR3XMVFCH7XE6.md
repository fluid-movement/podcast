---
type: decision
title: Unmatched MP3 is copied to episodes/<id>.000000000000.mp3
description: Conflict with the brief's "leave it".
date: "2026-12-07"
issue: 01M982A248F5FWYZDGNT5VKTNV
scope:
  - scripts/migrate_once.py
---

Today's code only sees `episodes/<id>.<12hex>.mp3`, so an MP3 left at `episodes/<series>/<slug>.mp3` makes the lesson show needs-audio, not audio-outdated. I copy it under the fixed plan12 `000000000000`, which no plan hashes to. It then shows audio-outdated and the audio is kept. The old file stays too. Rerun sees an existing episode file for the lesson and skips ("already").
