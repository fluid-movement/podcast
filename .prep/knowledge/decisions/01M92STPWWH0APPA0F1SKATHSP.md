---
type: decision
title: Episode description and title
description: 'The description is the lesson''s `description` frontmatter if set, otherwise "In this episode: <## headings of the script>", falling back to the title.'
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
scope:
  - src/podcasts/feed.py
---

The title is `<series> <episode>: <title>`, or `<series>: <title>` when there is no episode number. I added `itunes:category Education` because Apple needs a category; it is not configurable.
