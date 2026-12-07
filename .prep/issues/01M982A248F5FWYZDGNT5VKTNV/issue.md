---
title: One-off migration of existing lessons, scripts, MP3s and chunks
kind: code
parent: 01M982A1X0HPS1XXQ6FJ1265SW
depends_on:
  - 01M982A22F1WVHSEDP530CAQKQ
---

Move the user's existing lessons, scripts, MP3s and chunk cache to the new layout without re-synthesis, without paid script regeneration and without losing anything.

- A one-off `scripts/migrate_once.py` (not a CLI command), dry run by default, `--apply` to write.
- It computes every verdict before writing anything: per lesson the id to write, whether its script's legacy notes hash matched (then write `{id, inputs, body_sha}`), whether its MP3's old stamp (`build/<series>/<slug>/rendered.hash` vs the legacy render hash) matched (then copy the MP3 to `episodes/<id>.<plan12>.mp3`, else leave it so the lesson shows audio-outdated), and which cached chunks map to new keys.
- Legacy comparisons ignore fields the migration adds (id, inputs, body_sha), so a rerun after an interruption reaches the same verdicts (idempotent).
- It copies, never moves or deletes: chunks to `cache/chunks/<new key>`, MP3s to the new name. build/ and old MP3s stay as the backup until the user deletes them.
- Acceptance on the user's real data (run by the user, dry run first): afterwards `podcast status` shows the migrated lessons done with 0 chunks to synthesize.

## Open questions
