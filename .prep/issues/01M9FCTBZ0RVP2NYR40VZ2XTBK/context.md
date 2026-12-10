Files:
- src/podcasts/audio.py: trim_silence (absolute RMS 0.01 on 20 ms frames, keep_ms=60), frame_rms. Add peak-relative trimming, fade helper, and a "ends voiced" detector here.
- src/podcasts/render.py: render_chunk synthesises, writes trim_silence(audio) as a try, transcribes, computes WER, retries with seed+attempt up to check.retries. Truncation detection must look at the raw TTS output (before trimming). preview_voice also trims; apply the same processing.
- src/podcasts/voices.py:46 trims the reference clip with keep_ms=120; keep that working (it slices the take first).
- src/podcasts/stt.py: _words / word_error_rate; add number normalisation there so both sides normalise identically.
- src/podcasts/plan.py:69 chunk_key = sha(model, ref_bytes, ref_text, text, temperature, seed, language). Add a post-processing version constant to the key (e.g. CHUNK_PROCESSING = "2"), so new renders do not reuse chunks trimmed the old way. plan_hash derives from chunk keys, so lessons become audio-outdated: intended.
- Tests: tests/test_render_plan.py and tests/audio_helpers.py hold existing render/plan tests and synthetic audio helpers; TTS and Whisper are faked there. Reuse those fakes.
- Chunk JSON sidecar ({"text", "wer"}) may gain a field (e.g. "clean_end": bool); readers elsewhere (grep for '.json' in cache use) must tolerate it.

Notes:
- The sample rate is 24 kHz; speech peak frame RMS is typically about 0.2-0.35.
- Full checks: uv run pytest -q && (cd tui && go test ./... && go vet ./...); pytest budget 60 s.
