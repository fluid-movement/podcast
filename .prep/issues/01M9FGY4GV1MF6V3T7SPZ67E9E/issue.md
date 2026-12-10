---
title: Render each lesson in batch rounds
kind: code
parent: 01M9FGWPHXDWFF8YPMR7FNM9F5
depends_on:
  - 01M9FGY3BEHMTCGFGNXZ9SDB5H
  - 01M9FGY3Z1MRA3HNQF2GAXXFDF
---

## Requirement
A lesson's missing chunks are sorted by text length and synthesized in batches of up to `tts.max_batch` (default 1, today's behaviour). Every try gets the Whisper and clean-ending check; failed chunks (including cap hits) form the next round, up to `check.retries`, then the best try per chunk is kept by today's ranking. Batches never mix lessons; the next lesson starts after the current one is assembled. Lessons already done are filtered again after the render lock is taken. Missing scripts are written inline and atomically (temp file and rename).
## Open questions
