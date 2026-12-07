---
title: Feed keeps every lesson with audio; valid URLs and XML
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M97TEJYNPZR9M1805QVCNRH2
---

The feed must be stable for a podcast app across re-render, edit, delete and publish. Decision: an episode stays in the feed until its lesson is deleted (see knowledge).

- Feed membership: every lesson whose MP3 exists is in the feed, whatever its state (done, script-outdated, audio-outdated), with its current MP3. Re-rendering swaps the audio under the same GUID. Deleting the lesson notes removes the episode. Today `collect_episodes` only takes "done" lessons, so a global setting change (voice, tts, audio, pronunciations) empties the feed on the next publish.
- Episode URLs must be valid: percent-encode each path segment of enclosure URLs (file names with spaces, `?`, `#`, `&`, non-ASCII). The local site file names may stay as they are or be made URL-safe; the feed URL must resolve to the uploaded object.
- feed.xml must always be well-formed XML: strip characters XML 1.0 does not allow (control characters) from all text.
- `itunes:episode` and the series number in titles use the validated integer episode number.
- Add `atom:link rel="self"` pointing at the feed URL (validators expect it).
- A lesson whose MP3 cannot be read (ffprobe fails) makes `podcast feed`/`publish` fail with a clear message naming that lesson, not a traceback, and never silently drops the episode.
- `podcast feed --json` reports, per episode, its state so the caller can see outdated audio is being served.

## Open questions
