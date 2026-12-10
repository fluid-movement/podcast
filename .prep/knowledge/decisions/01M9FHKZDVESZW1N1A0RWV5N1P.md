---
type: decision
title: scripts/migrate_once.py uses the engine identity
description: It called `chunk_key(tts["model"], ...)`, which would now copy chunks to keys that `plan()` never looks up.
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - scripts/migrate_once.py
---

It now calls `engine_for(tts).identity()` once per lesson. This makes the migration claim legacy chunks for the new engine, as it already did without checking `CHUNK_PROCESSING`. The script is listed neither in the brief nor as intentionally outdated, so check whether you want it left like this.
