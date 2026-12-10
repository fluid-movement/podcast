---
type: decision
title: 'Engine identity in the chunk key: model-file content hashes plus exactly pinned mlx-audio'
description: 'Chunk key replaces the model id with engine.identity(): engine name, HF blob hashes of config, generation_config, weights and speech tokenizer, the exactly pinned mlx-audio version and the generation rule (batch path, token-cap handling). Model downloaded once, then loaded offline. Seeds become nominal (batch_generate cannot seed items); chunks need not be bit-reproducible. Reason: invariant that a chunk is reused only for identical audio inputs; user accepted that a deliberate library upgrade marks every episode outdated.'
date: "2026-12-10"
issue: 01M9FGWPHXDWFF8YPMR7FNM9F5
---


