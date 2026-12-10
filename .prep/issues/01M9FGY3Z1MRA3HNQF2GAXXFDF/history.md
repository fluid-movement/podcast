- 2026-12-10T08:27:28Z claude-code: orchestrate: impl sonnet, check sonnet, wt /Users/andre/coding/apps/podcasts-wt/assembly

- 2026-12-10T08:34:36Z claude-code: Implemented, ready for check: Split a pure `assemble(plan, cache)` out of `render_lesson`. Progress now counts committed chunks. Lessons are named by frontmatter id in the log, lock, `jobs --json` and the TUI. `jobs` takes the lock before it reads the log, and `cache/tmp` is emptied when a render takes the lock. The change is uncommitted in the worktree `/Users/andre/coding/apps/podcasts-wt/assembly`.

- 2026-12-10T08:37:20Z claude-code: gate c1adcde: 247 passed, 6 skipped in 70.73s (over 60s budget; TestPublishMachine pre-existing 40s); go test+vet ok

- 2026-12-10T08:39:39Z claude-code: Check failed: None found with the change. Commands run: - `uv run pytest -q -x -p no:cacheprovider` with `-k` filters on `tests/test_jobs.py` and `tests/test_render_plan.py`; on the unmutated code, 8 targeted tests passed. - `go test ./...` in `tui`, for the two Go mutations only.
