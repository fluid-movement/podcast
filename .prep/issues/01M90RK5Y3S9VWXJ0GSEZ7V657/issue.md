---
title: 'Render scripts to audio: cloned voice, chunk cache, Whisper check, MP3 with chapters'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M90RK5TQVQ38H295Y17QAC8V
  - 01M90RK5ZVSZYW0AVSYDJZ5X0R
---

`podcast render <file|dir>` writes the script if missing, then renders each paragraph chunk with Qwen3-TTS Base cloning voices/<voice>.wav (+ .txt transcript). Chunks are cached by hash of text, voice and TTS settings, so editing one paragraph re-renders only that chunk. Each chunk is transcribed with Whisper; chunks above max_wer are re-rendered with another seed (best attempt kept). Assembly inserts sentence, paragraph and section pauses, normalizes loudness to -16 LUFS and writes episodes/<series>/<name>.mp3 with ID3 title, series and chapter markers from ## sections. Render keeps the Mac awake via `awake run`. Up-to-date lessons are skipped.

## Open questions
