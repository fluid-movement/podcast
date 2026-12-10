---
type: decision
title: Engine seam is the registry, not `render._synth`
description: '`render._synth` and `_tts` are gone.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
scope:
  - src/podcasts/engines/**
  - src/podcasts/render.py
  - tests/**
---

`Engine.identity()`, `synthesize(texts, voice, settings) -> [Result(audio, sample_rate, hit_cap)]` and `download()` are the interface. `tts.engine` (default `qwen3-mlx`) selects a factory in `engines.ENGINES`. Tests register fakes. `tests/conftest.py` has an autouse fixture, `fake_engine`, that replaces the default engine. Its default behavior raises, so a test never reaches a real model by accident. `tests/engine_helpers.py` holds `FakeEngine`.
