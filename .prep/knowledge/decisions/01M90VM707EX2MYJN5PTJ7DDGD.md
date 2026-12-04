---
type: decision
title: Hugging Face downloads use plain HTTP (HF_HUB_DISABLE_XET=1)
description: On this connection the hf-xet downloader stalled silently for 20+ minutes on several models (Chatterbox, Qwen3 Base) with no error, while plain HTTP downloads worked. Plain HTTP times out and retries instead of hanging, so the CLI and comparison scripts set HF_HUB_DISABLE_XET=1.
date: "2026-12-04"
scope:
  - '**'
---


