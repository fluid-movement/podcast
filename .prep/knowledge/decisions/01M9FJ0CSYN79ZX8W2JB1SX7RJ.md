---
type: decision
title: hit_cap uses the cap batch_generate saw
description: '`_CapTokenizer` is now always installed, including at factor 1.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/engines/qwen3_mlx.py
---

It records, per text, the length it returned to `batch_generate`, meaning calls from a frame named `batch_generate`. The adapter computes each row's cap from that recorded length. If the proxy was never consulted, it falls back to the unscaled cap from the real tokenizer. A broken proxy therefore over-reports `hit_cap=True` and never hides truncation. The old adapter-side cap computation from `cap_factor` is gone.
