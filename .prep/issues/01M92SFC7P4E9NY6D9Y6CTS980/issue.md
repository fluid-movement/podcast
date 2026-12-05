---
title: Publish lessons as a podcast feed on R2
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Get rendered lessons onto the user's phone as a podcast. The user subscribes to one public feed URL in Pocket Casts (any podcast app must work) and picks up lessons there, using the app's per-episode resume and Up Next queue.

Scope (simplest solution, settled with the user):
- One feed for all topics/series. No per-series feeds, no `feed` setting; splitting can come later if the feed gets cluttered.
- `podcast feed` builds a local `site/` folder (gitignored): `feed.xml`, the episode MP3s and a square cover image. Output depends only on rendered episodes in `episodes/` and config, so it is testable offline.
- `podcast publish` runs the feed build, then uploads `site/` to a Cloudflare R2 bucket with rclone (only changed files). No server or application: R2 serves the files statically via public bucket access. The upload destination (rclone remote/bucket path) and the public base URL come from podcast.yaml; credentials stay in rclone's own config, never in the repo.
- Feed: standard podcast RSS 2.0 with the iTunes namespace tags Apple/Pocket Casts/Overcast accept (channel title, author, description, image, language, explicit=false, type episodic). Feed title/description/author configurable in podcast.yaml with sensible defaults.
- Episodes: title includes the series (e.g. "Elasticsearch 1: How Elasticsearch finds your documents"), enclosure with byte length and audio/mpeg, itunes:duration, description from the lesson. Chapters already embedded in the MP3s stay as they are.
- Stable GUID per lesson (series + lesson slug), so a re-render replaces the episode instead of duplicating it. The enclosure URL should change when the audio changes (e.g. content hash in file name or query) so apps fetch the new audio.
- Stable pubDate: recorded the first time an episode is published and kept on republish. Store it locally outside git (lesson content is not versioned; e.g. a small state file under site/ or build/), not in a committed file.
- Cover image: generated simple square image (at least 1400x1400, Apple's minimum) with the feed title; a user-provided image path in config overrides it.
- TUI: a publish action that calls `podcast publish` (format rules live only in the Python CLI; the TUI never builds the feed itself), showing success or the error.
- README: one-time setup steps (Cloudflare account, R2 bucket, enable public access / r2.dev URL, API token, rclone remote config, podcast.yaml keys, subscribe by URL in Pocket Casts). Add rclone to the justfile install/check if the project installs tools there.
- `podcast check` should validate the new config keys like other settings.

Out of scope: Audiobookshelf or any self-hosted server; per-series feeds; automatic publish after render (publish is an explicit command). Live upload to a real bucket is not part of automated tests; tests use a local rclone destination or a stub.

## Open questions
