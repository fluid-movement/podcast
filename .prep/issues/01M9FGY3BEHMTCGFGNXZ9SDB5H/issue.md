---
title: Engine adapter interface with a Qwen3 batch adapter and an exact engine identity
kind: code
parent: 01M9FGWPHXDWFF8YPMR7FNM9F5
---

## Requirement
The TTS model sits behind a small engine interface so another model is one adapter module plus config (`tts.engine`, default `qwen3-mlx`). The qwen3-mlx adapter synthesizes a list of texts in one call through the library's static batch path with one shared voice reference, for any batch size including one, and reports per item whether it hit the batch path's token cap. The chunk key uses the engine's identity instead of the model id: engine name, content hashes of the model files that shape audio, the exactly pinned library version and the generation rule; the model is downloaded once and loaded offline. Voice preview derives its key through the same function and refuses while a render holds the lock (one model per machine).
## Open questions
