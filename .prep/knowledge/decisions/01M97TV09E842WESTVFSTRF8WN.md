---
type: decision
title: Legacy whole-file notes hashes are migrated on read
description: Accepting the old hash alone left existing lessons outdated after a description edit (review finding). lesson_status rewrites only the notes_hash line of a script whose stored hash equals the old whole-file hash of unchanged notes, and rewrites rendered.hash only if it matched before, so stale audio is never marked done.
date: "2026-12-07"
issue: 01M97TEJYNPZR9M1805QVCNRH2
---


