---
title: Stable lesson identity and status (notes hash, render stamp, collisions, episode numbers)
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Lesson identity and status must be stable so the feed built on top of them is stable. A bug probe (2026-12-07) reproduced these problems:

- Editing a feed-only frontmatter field (e.g. `podcast set <lesson> description=...`) makes a "done" lesson "script-outdated", because `notes_hash` covers the whole notes file. Rendering does not bring it back; only `script --force` (a new Claude-written script, so new audio) does. Fix: the notes hash covers only what the script is generated from (the body and the frontmatter keys scriptgen uses). Keys that only affect audio are already in `render_hash`; `description` affects nothing but the feed. Existing scripts whose stored hash was computed the old way must not all turn outdated after the change (e.g. accept the old hash too, or migrate on read).
- The render stamp (`build/.../rendered.hash`) is computed at the end of a render, so a script/voice/pronunciation edit during a render is recorded as rendered although the audio has the old content. Compute the hash from the inputs the render actually used (at its start) and write that.
- Two lessons can share one MP3, build dir and feed GUID: same series + same file name in different folders, folders like `Foo Bar` and `foo-bar`, or series names that slugify to the same text (all non-Latin names become `misc`). `podcast check` (and render/feed) must report such collisions clearly, naming both notes files.
- Series slugs drop accented letters ("Élastic" becomes "lastic"): transliterate accents (unicode NFKD) instead of dropping. Plain ASCII names must slugify exactly as before so existing GUIDs and paths do not change.
- `episode` accepts "1", 1.0, true, negatives and duplicates silently. `podcast check` must reject non-integers, booleans and numbers below 1, and warn about duplicate episode numbers within a series.

Out of scope: GUID stability when a lesson file is renamed or its series changes (document in README that this makes a new episode).

## Open questions
