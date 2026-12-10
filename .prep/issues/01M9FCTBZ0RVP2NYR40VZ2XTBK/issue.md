---
title: 'Chunk edges sound cut off: gentler trim, fades, truncation retry, number-aware WER'
kind: code
---

## Requirement

The listener hears the voice "cut off" at some chunk boundaries in rendered episodes (user report after episode 1). Make chunk edges sound natural, and stop wasting retries on number formatting.

## Diagnosis (measured on the 297 cached chunks of elasticsearch-01)

- No words are dropped: every chunk with WER >= 0.05 differs only by Whisper writing digits ("64" vs "sixty four", "bm25" vs "b m twenty five") or compound spellings.
- `trim_silence` (src/podcasts/audio.py) uses an absolute RMS threshold of 0.01 on 20 ms frames and keeps 60 ms. In almost every chunk it cuts exactly 60 ms after the last frame above 0.01, chopping the soft decay of the final word, with no fade, straight into digital silence (sentence/paragraph pauses are zeros).
- 23 of 297 chunks (~8%) end while still voiced (last frame above threshold): the TTS model itself stopped mid-sound. Whisper still recognises the last word, so the WER check passes them.
- ~41 chunks had WER >= 0.05 and 10 kept "still at WER" after 3 tries, almost entirely due to digit formatting: wasted render time.

## Wanted

1. Gentler trimming: threshold relative to the chunk's own peak (e.g. about -40 dB re peak frame RMS, with a small absolute floor), tail margin around 200 ms, head margin around 60-80 ms.
2. Short fades on every chunk: fade-in ~10 ms, fade-out ~30-50 ms (raised cosine or linear), applied after trimming.
3. Detect a truncated ending (the raw TTS output's last ~30-40 ms still voiced relative to the peak) and treat it as a failed try in render_chunk, like a WER miss: retry with the next seed; if all tries fail, keep the best try (prefer clean ending among tries meeting WER, else lowest WER) and log it. The fade still applies.
4. WER normalisation: before comparing, normalise numbers in both script text and transcript (spelled-out English numbers and digits to one form, e.g. digits; "BM25"-style letter+digit tokens; split/joined compounds where cheap). Keep it simple and deterministic; no new heavy dependencies unless clearly justified.
5. voices.py also calls trim_silence (keep_ms=120 for the reference clip); keep its behaviour sensible and don't change the stored reference clip semantics.

## Constraints

- Chunk cache keys come from the render plan (decision 01M9823NG6E2BT39PZB38QJNET). Changing trim/fade changes chunk audio, so the plan key must include a processing version so old cached chunks are not reused for new renders (otherwise the fix never applies to existing text). Check how plan keys are built and add e.g. a post-processing version constant to the key. Existing episodes then show as audio-outdated; that is expected (they stay in the feed per 01M97T903TW4KMWMMXNRT0JKXF).
- Tests use synthetic numpy signals and fixtures; never run real TTS, Whisper models, or the network. Do not touch cache/, episodes/, lessons/.
- Each new test is shown to fail once against reverted or mutated code.

## Open questions
