---
type: decision
title: Raising the cap
description: Settings carries `cap_factor`, an int.
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/engines/qwen3_mlx.py
  - src/podcasts/render.py
---

After a try with `hit_cap`, `render_chunk` multiplies it by `CAP_RAISE` (2) for the next try. The library takes no argument that raises the per-row cap, because it computes `min(max_tokens, max(75, 6*len(tokenizer.encode(text))))`. The adapter therefore swaps in a proxy tokenizer for the duration of the call. The proxy lengthens `encode()` results only when the caller's frame is `batch_generate`, so prompt encoding is untouched. This relies on Python 3.12 inlining comprehensions, which the project pins. The adapter passes `max_tokens=8192` explicitly, because the library default of 2048 would be a second cap. `hit_cap` is `token_count >= max(75, 6*tokens*factor)` capped at 8192, computed by the adapter. All of this is in `GENERATION_RULE`.
