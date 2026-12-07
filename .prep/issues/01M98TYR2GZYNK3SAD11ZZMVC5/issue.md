---
title: 'Feed chapters: podcast:chapters JSON derived from the MP3''s ID3 chapters'
kind: code
---

Feed episodes carry Podcasting 2.0 chapters (`<podcast:chapters>` JSON) in addition to the ID3 chapters already embedded in each MP3, so podcast apps that read feed chapters (Pocket Casts lists "chapters sourced from the Podcast Index") show them, also before the episode is downloaded.

User request (2026-12-07): "what would we need to do to get chapters working in pocket casts? research and implement this, and add it to our current episode and publish it".

Research: the MP3's ID3 chapters are already correct (ID3v2.3, CTOC top-level+ordered, one CHAP with TIT2 per `##` section; verified with mutagen). Pocket Casts reads ID3 MP3 chapters and Podcast Index chapters. JSON Chapters spec: https://github.com/Podcastindex-org/podcast-namespace/blob/main/chapters/jsonChapters.md: root `{"version": "1.2.0", "chapters": [{"startTime": <seconds>, "title": ...}]}`, chapters ascending by startTime, file served as `application/json+chapters`; feed tag `<podcast:chapters url="..." type="application/json+chapters"/>` in the item, namespace `xmlns:podcast="https://podcastindex.org/namespace/1.0"`.

What:
- The chapters JSON is derived from the MP3's own embedded chapters (ffprobe), so the MP3 stays the single source; no render change, and already rendered MP3s get JSON without re-rendering.
- One JSON object per episode MP3, named after it (e.g. `<mp3 stem>.chapters.json`), uploaded by publish with the JSON content type and the same lifecycle as the MP3: uploaded when missing, referenced by the feed, retired and pruned with the usual grace period.
- An MP3 without chapters gets no JSON and no tag.
- `podcast feed`/dry-run and the TUI keep working; no network in tests.

## Open questions
