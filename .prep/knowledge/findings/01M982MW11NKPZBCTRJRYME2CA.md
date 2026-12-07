---
type: finding
title: Mutations each test was shown to fail against
description: '- Removed `@_clean_errors` from `status`.'
date: "2026-12-07"
issue: 01M982A1YVW66PYA62W8A6K42W
---

6 tests failed in tests/test_clean_errors.py: status with each of the 4 bad inputs, the stderr-line test and the exception test.
- Replaced the `"tts" not in data` check in `load_config` with `if False:`. `test_invalid_config_names_the_key_at_load[None-tts]` failed with a KeyError.
- Renamed `"state"` to `"status"` in `lesson_status`. `TestRealCLI` failed (State came back empty).
- Renamed `"new"` to `"added"` in the `publish --dry-run` result. `TestRealCLI` failed on the missing key.
- `TestRealCLIErrorIsUnwrapped` and the "does not read the config" cases were not mutation-tested separately. The decorator mutation above covers the decorator for status only.
