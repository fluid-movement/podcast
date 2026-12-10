---
outcome: done
by: claude-code
at: 2026-12-10T09:02:45Z
evidence: 61ea95e
---

I checked commit 61ea95e in /Users/andre/coding/apps/podcasts-wt/bench (diff e7c02a1..61ea95e) and changed nothing. All three criteria are met. The worktree is back at 61ea95e and clean, with no __pycache__ left. I did not write the check-report.md file, as instructed. This report is returned directly.

Commands run:
- `uv run pytest tests/test_bench.py -q`: 3 passed.
- `uv run pytest tests/test_batch_render.py tests/test_engines.py -q`: 30 passed.
- Seven mutations of `src/podcasts/render.py`, each followed by `uv run pytest tests/test_bench.py -q` under `timeout 120`, then `git checkout src` and a `__pycache__` delete. The first attempt used BSD sed and applied nothing, so I redid them with a Python replace script. The results below come from the second run.

| Mutation | Test that failed |
|---|---|
| Chunks written to `lesson.root/cache/chunks` instead of `run/chunks` | `test_bench_prints_one_row_per_batch_size_and_writes_nothing_to_the_chunk_cache` (the cache-empty assert) |
| `try_acquire` removed | `test_bench_refuses_while_a_render_runs` |
| `p.chunks[:BENCH_CHUNKS]` changed to `p.chunks` | `test_bench_takes_only_the_first_24_chunks` |
| `max_batch=size` dropped from the `render_chunks` call | the rows test (batch-size sequence assert) |
| `bool(hit_cap)` changed to `0` | the rows test (cap-hits column) |
| `rmtree(work)` removed from the `finally` | the rows test (bench folder must be gone) |
| `release()` removed | the rows test (`jobs.holder()` must be `None`) |
| `retries=0` changed to `retries=2` | the rows test |

Safety:
- The new tests use only the autouse `fake_engine` fixture, which patches the default engine factory.
- They use `_use_fake_render`, which patches `render_mod.transcribe`, `word_error_rate` and `_encode`.
- `tests/test_bench.py` has no references to `claude -p`, `mlx_whisper` or `import mlx`. Nothing in the new tests can reach real TTS, Whisper or `claude -p`.

Unchanged render:
- `render_chunks` gets `stats`, `max_batch` and `retries` as optional arguments defaulting to `None`.
- `None` falls back to the configured values, and every `stats` update is guarded by `if stats is not None`.
- The existing `test_batch_render.py` and `test_engines.py` pass, so a render with no bench arguments behaves as before.

README: the command in it, `podcast set <lesson> tts.max_batch=4 --project`, matches `set_`, which has a `--project` option. `tts.max_batch` is validated as an int from 1 to 64 (`project.py:340`), as the README says.
