# findings

## Entries

* [check does not type-validate tts/audio/check values](/findings/01M90VXYAP1X2KCZ32508A97XH.md) - podcast set tts.temperature=abc is accepted because check_lesson does no type validation of numeric settings; the error would only surface at render time. Worth adding type checks (numbers for temperature, seed, max_wer, pauses, loudness) to check_lesson so the TUI's set gets immediate feedback.
* [Stale lesson-lock takeover can race](/findings/01M918AJZZK6QFAZRN3F8PTYDC.md) - Two renders starting at the same moment after a crash can both see the same stale lock; one may unlink the other's fresh lock before creating its own. Needs a crashed job plus a simultaneous start; acquisition retries up to 5 times. Fix if it shows up: take over via atomic rename of the stale lock instead of unlink+create.
* [`podcast check` without `lessons/`](/findings/01M92STPWWBQKHTA7DQ5141SF4.md) - `lessons/` is gitignored, so a fresh checkout or worktree has no such folder.
* [Tests and tools](/findings/01M92STPWWGBXC7K5FJ8GJJA1G.md) - `rclone` is not installed on this machine, so `test_publish_to_local_rclone_destination` (a real rclone run against a local directory) is skipped here.
* [Custom publish.cover size not checked](/findings/01M92SYVFH9ZQMK1BYHXMRE2CY.md) - podcast check only checks the cover's extension and existence, not Apple's 1400px minimum. Low impact; Pocket Casts accepts smaller images.
* [Mutations each test was shown to fail against](/findings/01M982MW11NKPZBCTRJRYME2CA.md) - - Removed `@_clean_errors` from `status`.
* [Checks run](/findings/01M982MW12GQJEBM40N7FQHV3P.md) - - `uv run pytest`: 122 passed, 7 skipped, about 38 s.
* [Skipped cases in test_bad_input_is_one_json_error](/findings/01M982MW12Q4SFKGGPYC6BZADK.md) - - Broken script frontmatter is skipped for feed, publish and `publish --dry-run`.
* [Mutations each test was shown to fail against](/findings/01M9834BD6WF0JCB6SMFQWJ2FR.md) - Each mutation was applied to `plan.py` or `render.py` and reverted afterwards.
* [Existing tests were adapted, not loosened](/findings/01M9834BD776Z1TDR9YG2HGFD8.md) - `tests/audio_helpers.py` (`put_audio`, `drop_audio`) places fake MP3s at the current-plan name.
* [New tests: tests/test_identity.py (17 tests)](/findings/01M983VDM66TWVWE0E7X9B9332.md) - They cover refusal without an id (notes mtime and content unchanged), duplicate ids, moving or renaming notes, inputs staleness, the brief contents, hand-edit protection with `.prev`, the prompt and model notice, the unpinned model, and the status snapshot.
* [Fixtures were updated for ids](/findings/01M983VDM6AEQJM83MHE56MF09.md) - Every test fixture and `tui/real_cli_test.go` now writes an `id`.
* [Unmatched scripts are not marked stale](/findings/01M98952GZED6MZYT420B85TM2.md) - An unmatched script (legacy notes hash differs from the notes) is left unchanged.
* [Mutations each test was shown to fail against](/findings/01M98952GZG0VEX0163CCS2AYJ.md) - - Dry-run test: `--apply` forced on (the dry-run guard removed).
* [Pyc staleness when mutating](/findings/01M98952GZR92ATS79GH3ZA7S8.md) - When mutating a same-size copy of the script within the same second, `scripts/__pycache__` held a stale pyc.
* [Hand-edited scripts](/findings/01M98952H0AKS4TZVTD4DH316B.md) - A hand-edited script whose notes hash still matches gets `body_sha` of its current body.
* [Tests are fast](/findings/01M9895BTSEMW7M9TN3Y6HZQ7N.md) - The two ~11 s job tests are gone.
* [Stray processes during a mutation run](/findings/01M9895BTSMNAJY4VS9NCYK2VV.md) - One mutation run (`start_new_session` dropped) hit the tool timeout and left stray `fake_podcast.py` and `sleep 60` processes.
* [Mutations each test was shown to fail against](/findings/01M989BV1BNM0R1TM6S99EF4KN.md) - - Dry-run test: `--apply` forced on (the dry-run guard removed).
* [Pyc staleness when mutating](/findings/01M989BV1C09CD3QQ9XSVNP30H.md) - When mutating a same-size copy of the script within the same second, `scripts/__pycache__` held a stale pyc.
* [Unmatched scripts are not marked stale](/findings/01M989BV1CQ1CG8794CYWACGDM.md) - An unmatched script (legacy notes hash differs from the notes) is left unchanged.
* [Hand-edited scripts](/findings/01M989BV1DMGPDQN600JXB5A3X.md) - A hand-edited script whose notes hash still matches gets `body_sha` of its current body.
* [Mutation evidence (each applied to the guarded code, tests run, then reverted)](/findings/01M98AV40E4QRT4T554YE3ZDXT.md) - - Date existing GUIDs from now: 4 example tests and the stateful suite fail.
* [Not mutation-checked](/findings/01M98AV40F5SK9PR8WDVYQPEGJ.md) - The older example tests carried over unchanged (check/identity/status/slug, `test_clean_errors`, the `.env` and secret-redaction tests) were not re-mutated.
* [rclone behaviour (v1.76 on a local folder)](/findings/01M98AV40F6CK6RCXTYKMCHTE5.md) - - `lsjson` of a missing directory exits 3.
* [Qwen3 Base cloning keeps both reference voices consistent across chunks](/findings/01M98ENV0485VERR66PV1DRM4G.md) - Five expressive lecturer_male VoiceDesign variants were rendered (base, expressive, storyteller, mentor, radio; out/qwen3-lecturer-variants/). Reference clips voices/lecturer_male and voices/storyteller (cut from lm_storyteller) were cloned with Qwen3 Base over a multi-chunk lecture (out/clone-check/). User judged both consistent and fine for now (2026-12-07); both stay available, chosen per config or lesson.
* [Mutations that make the new tests fail](/findings/01M98V4CHZEAR41432K7Z7T025.md) - - Header changed to a different value: `test_chapters_json_tag_and_namespace`.
* [Survivor mutation with a redundant guard](/findings/01M98V4CHZFHPST5P9SZN5YDCQ.md) - Removing only the explicit chapters keys from `feed_keys` in `publish()` does not fail any test.
* [Existing tests stub read_chapters](/findings/01M98V4CJ0699623E453YAWCV4.md) - The `project` fixture in `tests/test_feed.py` stubs `feed_mod.read_chapters`, keyed by the audio bytes, because its fake MP3s cannot be read by ffprobe.
* [publish summary and dry run do not count chapter changes](/findings/01M98V9YS0P2QAMZN9RP35GDHP.md) - First publish after the chapters feature added a podcast:chapters tag and uploaded the JSON, yet reported '0 new, 0 updated' and the dry run listed no changes: diff() compares only enclosure/title-style fields and dry-run skips ffprobe, so a chapters-only change is invisible in both. Harmless (publish still writes the right feed) but misleading.
* [Mutations that made the new tests fail](/findings/01M9AEX6W60M0WF8PWNG5JVG37.md) - Each mutation was applied to the source on its own, the tests were run, and the source was then restored.
* [Prefix test needs the prefix folder to exist](/findings/01M9AEX6W7QV0EHA2XNNFYW1CT.md) - A local-folder publish with `publish.prefix` refuses when the prefix folder is missing.
* [New assertions and the mutations they catch](/findings/01M9AF3AE5BV5Z0KG3P8S8E3S3.md) - - The index.html PUT must carry `Content-Type: text/html; charset=utf-8`.
