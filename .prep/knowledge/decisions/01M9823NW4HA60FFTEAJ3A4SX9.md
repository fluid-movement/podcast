---
type: decision
title: 'Publish guards: explicit removal, outdated audio ships, online-only diff'
description: 'Live episodes whose lesson is gone are listed and removed only with --remove (TUI: confirm), so a partial lessons folder cannot silently delete episodes. A lesson with an outdated MP3 (also never published) ships its current MP3; status shows it outdated. Unpublished changes (incl. title, description, cover) are computed online by publish --dry-run --json against the live feed; offline the TUI shows ''offline''. Accepted: Pocket Casts may keep an already-downloaded file after an in-place audio replace. Multi-machine publishing is a non-goal; locks are machine-wide only. Design iteration 2026-12-07 rounds 1-3, .prep/local/design/podcast-foundation/ (proposal-r4.md, findings.md); user accepted all recommendations.'
date: "2026-12-07"
scope:
  - src/podcasts/**
---


