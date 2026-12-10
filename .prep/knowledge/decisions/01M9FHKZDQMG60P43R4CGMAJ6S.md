---
type: decision
title: Model loads from a local folder
description: '`snapshot()` resolves the folder with `huggingface_hub.snapshot_download(model, local_files_only=True)`, or uses `tts.model` directly if it is a directory.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/engines/qwen3_mlx.py
---

The adapter then calls `mlx_audio.tts.utils.load(<folder path>)`. `get_model_path` returns an existing local path before it reaches `snapshot_download`, so no hub call happens on load. The one-time download is the new command `podcast download-model`, which calls `mlx_audio.utils.get_model_path(model)`. A missing model gives the problem "model ... is not downloaded: run `podcast download-model`".
