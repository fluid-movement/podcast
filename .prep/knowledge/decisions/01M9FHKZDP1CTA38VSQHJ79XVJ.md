---
type: decision
title: Identity string and what it hashes
description: 'The identity is: engine name, `mlx-audio==<installed version>`, `GENERATION_RULE`, then `path=digest` for these files.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/engines/qwen3_mlx.py
---

`config.json`, `generation_config.json`, `*.safetensors`, `model.safetensors.index.json`, and the `.json` and `.safetensors` files in `speech_tokenizer/`. A hub-snapshot symlink uses its blob name, which is already a content hash, so planning costs no multi-GB read. A plain file gets a sha256, cached per (path, size, mtime). Missing required files raise `EngineUnavailable`, which subclasses `FormatError`. I checked the file list against the real snapshot in `~/.cache/huggingface` (read-only).
