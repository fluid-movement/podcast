Files: src/podcasts/render.py (render_chunk retry loop, render_lesson), src/podcasts/cli.py render loop (to-do filter at ~line 272 runs before the lock), src/podcasts/scriptgen.py (~line 73 writes in place), podcast.yaml (tts.max_batch: 1).
Depends on S1 (engine.synthesize with batches, hit_cap) and S2 (assemble, progress events).
Seeds are nominal under batching (decision on the parent): new randomness per round comes from the advancing RNG.
Design (read first): /Users/andre/coding/apps/podcasts/.prep/local/design/parallel-render/proposal-r3.md (final), /Users/andre/coding/apps/podcasts/.prep/local/design/parallel-render/requirements.md, /Users/andre/coding/apps/podcasts/.prep/local/design/parallel-render/findings.md (absolute paths; .prep/local is not visible from worktrees, read it from these paths).
Rules: tests use fakes only (no real TTS, Whisper, claude -p or network); uv run pytest stays at or under 60 s; generated data (cache/, episodes/, lessons/) is not touched.
