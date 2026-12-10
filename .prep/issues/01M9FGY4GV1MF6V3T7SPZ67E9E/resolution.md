---
outcome: done
by: claude-code
at: 2026-12-10T08:57:11Z
evidence: e7c02a1
---

I read `git diff 4a7f718..1ff2303` in `/Users/andre/coding/apps/podcasts-wt/batch` (HEAD `1ff2303`) and ran targeted tests and four mutations, with `__pycache__` deleted between runs. The worktree is restored to `1ff2303` and clean.

Commands run, each under `timeout`:
- `uv run pytest -q tests/test_batch_render.py`: 4 passed.
- `uv run pytest -q tests/test_engines.py tests/test_render_plan.py tests/test_machine_interface.py tests/test_jobs.py tests/test_batch_render.py`: 101 passed. This covers the existing render, event-order and log-order tests that run at max_batch 1.
- Four mutations of `src` (listed under the criteria below), each reverted with `git checkout -- src`.

The three specific checks:
- **No real `claude -p`, TTS or Whisper in `tests/test_batch_render.py`.**
  - The file has no `monkeypatch.undo()`.
  - The autouse `fake_engine` fixture replaces the engine.
  - `_use_fake_render` stubs `transcribe`, `word_error_rate` and `_encode`.
  - The crash test patches `scriptgen.shutil.which` and `scriptgen.subprocess.run`, and does not undo them until teardown. The `subprocess.run` patch is process-wide while the test runs.
  - The autouse `render_lock` fixture uses a temp lock, and the queue folder sits beside it.
  - The re-filter test sets `PODCAST_NO_AWAKE=1`.
  - No network call was found.
- **Re-filter runs after `acquire`.** In `cli.py`, `acquire(keys, on_queued=queued)` is followed by the `todo` re-filter, then `release()` and "everything is up to date" if the list is empty. This comes before `empty_tmp(todo[0].root)`. Main's `queued` callback and the `leave` handler are intact. The test replaces `jobs.acquire` with a version that renders the lesson after the lock is taken, as a rival render would.
- **max_batch 1.** `render_chunks` runs one wave per chunk in plan order, each chunk through all its tries. The `chunk` and `retry` events and the `chunk i/n [section]` log line keep their order. Cache hits are emitted first, as before, because they are processed in the initial scan; this ordering was not tested directly. `render_chunk` is a wrapper, and the existing tests pass unchanged.

Minor observations that do not need a change:
- Duplicate chunk texts are rendered once, with one `chunk` event per position. No test covers this.
- `render_lesson` now emits `chunk` events after a chunk is committed (via the `on_done` callback). With max_batch above 1 the events are therefore not in plan order, but `index` and `committed` stay correct.
