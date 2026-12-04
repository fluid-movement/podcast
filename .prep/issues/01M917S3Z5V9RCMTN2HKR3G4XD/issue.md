---
title: Keep model-loading output off stdout in render --progress-json and preview
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Real runs showed the TTS library printing loading messages (Initialized encoder codebooks, Loaded speech tokenizer) to stdout, breaking the contract that render --progress-json prints only JSON lines and preview prints only the WAV path. Route all stdout, including native writes, to stderr during that work, after the awake re-exec so the exec does not inherit the redirect.

## Open questions
