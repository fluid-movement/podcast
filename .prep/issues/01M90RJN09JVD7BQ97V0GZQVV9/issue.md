---
title: 'Audio lesson pipeline: markdown notes to podcast episode'
kind: code
---

Point one command at a markdown lesson file (or a folder of them) and get a finished podcast episode: Claude writes a spoken script from the notes, local TTS (MLX, Apple Silicon) renders it in a fixed cloned voice, chunks are verified with Whisper, and the result is assembled into an MP3 with chapters. Project is git-versioned; generated audio and caches are not.

## Open questions
