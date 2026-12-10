---
type: finding
title: Mutations the new tests catch
description: Each mutation was applied, `tests/test_bench.py` was run, and the file was restored.
date: "2026-12-10"
issue: 01M9FGY5K02ZCRSNSPA5HMXFAV
---

All three made at least one test fail.
- **Chunk cache:** pointing the bench cache at `chunk_cache_dir(lesson.root)` makes `test_bench_prints_one_row_per_batch_size_and_writes_nothing_to_the_chunk_cache` fail. It fails on an earlier row assertion, because later sizes find the chunks cached, before it reaches the `cache/chunks` check.
- **Lock:** replacing `try_acquire` with `pass` fails `test_bench_refuses_while_a_render_runs`.
- **Batch size:** dropping `max_batch=size` fails the batch-sizes assertion `[1]*10 + [2]*5 + [4,4,2] + [8,2]` in the first test.
