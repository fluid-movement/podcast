---
title: Batched rendering with a swappable TTS engine and a render queue
kind: code
---

## Requirement

Renders use the machine's spare capacity: chunks of a lesson are synthesized in batches by one loaded TTS model, a second render started while one runs waits in line instead of being refused, and the TTS model can be swapped through one adapter module plus config. Qwen3-TTS stays the model.

Outcomes:
- A lesson renders faster at a batch size the user picked from a benchmark run on this machine, without lower quality (Whisper check, clean endings, no cut-off chunks).
- One rendering process and one model in memory per machine at any time, including voice preview and the benchmark.
- Episodes stay correct: script order, chapters, staleness by plan, chunks reused only for identical inputs including the exact model files and library version.
- `podcast jobs` and the TUI show truthful progress (committed chunks, ETA from wall-clock rate) and the waiting renders; cancel stops the render and every waiting one.

Design: /Users/andre/coding/apps/podcasts/.prep/local/design/parallel-render/proposal-r3.md (final), requirements.md and findings.md in the same folder.

## Open questions
