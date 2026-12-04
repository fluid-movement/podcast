# findings

## Entries

* [check does not type-validate tts/audio/check values](/findings/01M90VXYAP1X2KCZ32508A97XH.md) - podcast set tts.temperature=abc is accepted because check_lesson does no type validation of numeric settings; the error would only surface at render time. Worth adding type checks (numbers for temperature, seed, max_wer, pauses, loudness) to check_lesson so the TUI's set gets immediate feedback.
* [Stale lesson-lock takeover can race](/findings/01M918AJZZK6QFAZRN3F8PTYDC.md) - Two renders starting at the same moment after a crash can both see the same stale lock; one may unlink the other's fresh lock before creating its own. Needs a crashed job plus a simultaneous start; acquisition retries up to 5 times. Fix if it shows up: take over via atomic rename of the stale lock instead of unlink+create.
