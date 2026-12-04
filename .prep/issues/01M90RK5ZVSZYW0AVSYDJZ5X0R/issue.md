---
title: 'Voice management: save a reference voice from a clip'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

`podcast voice add <name> <clip.wav> [--seconds 15]` trims the clip at a silence near the target length, transcribes it with Whisper and saves voices/<name>.wav and voices/<name>.txt. `podcast voice list` lists saved voices. The first voice, lecturer_male, comes from the Qwen3 VoiceDesign comparison sample the user preferred.

## Open questions
