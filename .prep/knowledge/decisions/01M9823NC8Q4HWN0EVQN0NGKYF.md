---
type: decision
title: Lesson identity is a required frontmatter id
description: Every lesson's notes carry a required readable slug id (e.g. elasticsearch-01-how-search-works). It is the feed GUID and names the MP3, the bucket object and the script pairing; path, title and series are presentation only, so renames and series moves keep the episode. The agent skill writes it when creating notes; the CLI never writes notes except in the one-off migration (editor saves could otherwise drop a lazily written id). check/script/render refuse a lesson without an id and print the line to paste. Replaces five path-derived identities that kept producing collision bugs. Design iteration 2026-12-07 rounds 1-3, .prep/local/design/podcast-foundation/ (proposal-r4.md, findings.md); user accepted all recommendations.
date: "2026-12-07"
scope:
  - '**'
supersedes:
  - 01M97V77K38AR7X7R2RVMPWTAH
---


