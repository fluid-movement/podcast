---
title: check validates setting types
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

podcast check (and so podcast set) reports settings of the wrong type or range: tts.temperature, tts.seed, tts.max_chunk_chars, check.max_wer, check.retries, audio pauses, audio.loudness must be numbers in sensible ranges; voice and language strings. Today a bad value only fails at render time.

## Open questions
