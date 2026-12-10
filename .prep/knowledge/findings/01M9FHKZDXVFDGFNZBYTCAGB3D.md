---
type: finding
title: Library facts hold on 0.6.9
description: Checked in `.venv`.
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
---

`batch_generate` takes shared `ref_audio` and `ref_text`. With a reference clip, each row is capped by `min(max_tokens, max(75, 6*len(tokenizer.encode(text))))`. `token_count` is the number of generated tokens, so `token_count >= cap` means the cap was hit. The default `max_tokens` is 2048.
