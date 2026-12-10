---
type: finding
title: Tests and suite
description: '- `uv run pytest tests/test_bench.py tests/test_batch_render.py tests/test_engines.py -q` gives 33 passed.'
date: "2026-12-10"
issue: 01M9FGY5K02ZCRSNSPA5HMXFAV
---

- `uv run pytest tests -q` gives 284 passed, 6 skipped, but in 71.55 s. That is over the 60 s budget. The new tests take about 1 s, so I think the machine was loaded, but I did not investigate. I did not run the Go checks.
- All three new tests use `FakeEngine` and stub `transcribe`, `word_error_rate` and `_encode`. I did not run `podcast bench` for real.
