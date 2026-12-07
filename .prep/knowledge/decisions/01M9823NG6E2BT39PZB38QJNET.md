---
type: decision
title: Audio staleness comes from one render plan; the MP3 file name is its stamp
description: A pure plan(lesson) gives ordered chunk keys (text after pronunciations, model, ref wav bytes, ref txt, temperature, seed, language), pauses, chapters, encode settings and plan_hash. Render executes the plan, status only inspects it, so missed inputs (language, voice transcript) and false positives (script frontmatter, title edits) cannot recur. Chunks live in a global content-addressed cache/chunks/<key>.wav + .json, written tmp-then-rename, never rewritten, no gc. Audio is episodes/<id>.<plan12>.mp3, done iff the file for the current plan exists; render deletes the lesson's other MP3s after a successful encode. The voice wav is read once per render. No ID3 text tags (title/series/episode live only in the feed); chapters stay. Design iteration 2026-12-07 rounds 1-3, .prep/local/design/podcast-foundation/ (proposal-r4.md, findings.md); user accepted all recommendations.
date: "2026-12-07"
scope:
  - src/podcasts/**
---


