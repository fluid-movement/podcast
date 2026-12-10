---
type: decision
title: Parallelism by batching inside one engine; batches never mix lessons
description: 'The TTS engine runs in the render process (mlx-audio is not thread-safe; no engine/checker child processes). Up to tts.max_batch missing chunks of one lesson, sorted by text length, go through the library''s static batch_generate with one shared reference clip (continuous batching refuses a reference clip), for every batch size. Whisper check inline. Failed chunks form the next round. Default max_batch 1 until the user runs podcast bench. No overlap between lessons. Reason: one model copy (user: share one loaded model), batches of one plan share voice and settings by construction; length sorting raises useful GPU work from ~0.65-0.84 to ~0.97 (probe on the 5 real plans).'
date: "2026-12-10"
issue: 01M9FGWPHXDWFF8YPMR7FNM9F5
---


