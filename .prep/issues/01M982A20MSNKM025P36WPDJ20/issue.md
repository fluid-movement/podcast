---
title: 'Render plan and global chunk cache: exact audio staleness, MP3 name is the stamp'
kind: code
parent: 01M982A1X0HPS1XXQ6FJ1265SW
depends_on:
  - 01M982A1YVW66PYA62W8A6K42W
---

Audio staleness must be exactly "would a render now produce different audio?", and re-renders must never re-synthesize an unchanged chunk. Today `render_hash` and render's real inputs are separate code that has drifted: podcast.yaml `language` and voices/<v>.txt change the audio but not the hash; script-frontmatter-only and title edits change the hash but not the audio. The voice wav is read twice per render (key vs synthesis), so replacing it mid-render can store audio under the wrong cache key.

Target (decision "Audio staleness comes from one render plan"):
- A pure `plan(lesson)` returns ordered chunk keys (chunk text after pronunciations, model, ref wav bytes, ref txt, temperature, seed, language), pauses, chapters, encode settings and `plan_hash`. Render executes exactly this plan; status only inspects it.
- Global chunk cache `cache/chunks/<key>.wav` + `.json` (text, WER), written tmp-then-rename, never rewritten. No gc.
- Episode audio `episodes/<id>.<plan12>.mp3`: done iff the file for the current plan exists; a render stamps the plan computed at its start (an edit during a render leaves the lesson outdated). The tmp MP3 is written in another directory; after a successful encode render deletes the lesson's other `episodes/<id>.*.mp3`.
- No ID3 text tags (title/series/episode/artist live only in the feed); chapters stay.
- Status reports per lesson either "N chunks to synthesize" or "re-encode only" (plan changed but all chunks cached).
- Until the identity step lands, the lesson key used for the MP3 name may be the current path-derived slug; the identity step switches it to the required id.

## Open questions
