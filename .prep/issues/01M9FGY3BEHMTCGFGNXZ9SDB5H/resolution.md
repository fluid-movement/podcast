---
outcome: done
by: claude-code
at: 2026-12-10T08:45:19Z
evidence: 6c8d59f
---

Re-checked worktree /Users/andre/coding/apps/podcasts-wt/engine at 6c8d59f (diff c1adcde..6c8d59f). Did not write the report file this time (stale check-report.md on disk is from the earlier 732a44d check). Commands run: `uv run pytest tests/test_engines.py -q` (timeout 150) for the base and for each of three mutations, with `git checkout -q src` and __pycache__ deletion between runs; `git status` and `git rev-parse` at the end. Worktree restored to 6c8d59f and clean. Full checks cited as given: 272 passed, 6 skipped in 66.30s; go test and go vet ok.

Results:
- Base: tests/test_engines.py 25 passed.
- Mutation "proxy never scales" (frame name changed to "nope"): now fails test_adapter_raises_the_cap_the_library_applies (tests/test_engines.py:224, `assert not raised[0].hit_cap`). Previously this survived.
- Mutation "proxy never installed" (`model.tokenizer = proxy` replaced by `pass`): now fails the same test at line 224. Previously this survived.
- Mutation "hit_cap ignored" (forced False): fails test_adapter_reports_the_item_that_reached_the_token_cap and test_adapter_raises_the_cap_the_library_applies.
- A broken proxy now errs toward hit_cap=True: the adapter takes the cap from the lengths the proxy recorded, falling back to the unscaled cap when the proxy was never consulted. The line-224 failure is exactly hit_cap coming back True. Render then treats it as a failed try, so truncation is never hidden.
- New source guard test_pinned_library_still_computes_its_row_cap_from_encode_lengths asserts the pinned mlx-audio 0.6.9 batch_generate source still contains `max(75, len(self.tokenizer.encode(text)) * 6)`; it passes against the venv's library and would flag a library bump that changes the cap line.

Earlier verdicts for criteria 1, 2, 4, 5, 6 are unchanged (tests still pass in the base run); criterion 3's missing mutation coverage is now fixed.
