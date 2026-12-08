---
title: Publish a landing page (index.html) with subscribe links and inline episode players
kind: code
---

## Requirement

`podcast publish` also uploads a landing page, `index.html`, next to `feed.xml`, so opening the public URL in a browser (e.g. https://podcast.fluid-movement.de/) shows the podcast instead of a 404. Works on any S3-compatible store that serves an index document; nothing store-specific.

Content (user choices 2026-12-08):
- Podcast title, description, author and cover, from the same values as the feed.
- Subscribe: the feed URL shown and linked, plus one-tap links for Pocket Casts (`pktc://subscribe/<feed url without scheme>`), Apple Podcasts (`podcast://<feed url without scheme>`) and Overcast (`overcast://x-callback-url/add?url=<url-encoded feed url>`).
- Every episode in the feed, newest first: title, date, duration, description and a native `<audio controls preload="none">` player pointing at the episode's MP3.
- `<meta name="robots" content="noindex">`.

Form: one self-contained HTML file: inline CSS (system fonts, light and dark via prefers-color-scheme, readable on a phone), no JavaScript, no external requests; every text value escaped; `lang` from the feed language.

Behaviour:
- Rendered from the items of the feed this publish writes, so page and feed never disagree (a live item kept without a local MP3 appears too).
- Uploaded after feed.xml on every publish with Cache-Control: no-cache; prune never deletes it. The first publish's interim empty feed needs no page.
- publish --dry-run reports a missing index.html as an unpublished channel change, so an existing feed gets its page on the next publish. A page that exists is not diffed.
- With publish.prefix the page sits at <prefix>/index.html.
- README "Publish to your phone" mentions the page.

## Open questions
