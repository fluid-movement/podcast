---
title: 'Foundation redesign: lesson id, render plan, single published state'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Rebuild the pipeline's foundation on the design settled in three review rounds on 2026-12-07 (blind redesign, pre-mortem, minimalist; user accepted all recommendations). Today's code works, but identity is derived in five places, audio staleness is computed separately from what render uses (misses language and voice transcript, flags title and script-frontmatter edits), published state is spread over a bucket manifest, the live feed and a local site/ copy, and failed publishes leak objects. The target design has five concepts: Lesson (required id), Script (inputs hash, protected hand edits), Plan (render executes it, status inspects it), ChunkStore (global, content-addressed), Episode audio (file name is the plan stamp), plus a machine-wide render lock and publish lock, with the live feed.xml as the only published state.

Nothing has been published yet, so no feed compatibility is needed. The user's existing lessons, scripts, rendered MP3s and ~100 cached chunks must survive the migration without re-synthesis or paid script regeneration.

The children are independently shippable steps in order. The full design is in .prep/local/design/podcast-foundation/proposal-r4.md (gitignored, main checkout).

## Open questions
