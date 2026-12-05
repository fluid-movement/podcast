---
type: decision
title: Audio and cover file names carry a content hash
description: Enclosures are `episodes/<series-slug>/<lesson-slug>-<sha10>.mp3` and the cover is `cover-<sha10>.png`.
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - src/podcasts/feed.py
---

A re-render therefore changes the enclosure URL while the GUID (`<series-slug>/<lesson-slug>`) stays the same. `build_site` deletes files in `site/` that no episode or cover refers to any more.
