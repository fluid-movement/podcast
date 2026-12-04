---
type: decision
title: Reference voices are cut at a sentence end verified against the full-clip transcript
description: A reference clip ending mid-sentence or at a comma teaches the clone an unfinished intonation. Pause length does not separate commas from full stops for this voice, and Whisper punctuates a truncated clip as if the sentence ended, so each candidate cut is checked against the transcript of the whole clip.
date: "2026-12-04"
scope:
  - src/podcasts/voices.py
---


