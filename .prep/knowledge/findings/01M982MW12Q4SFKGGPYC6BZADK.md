---
type: finding
title: Skipped cases in test_bad_input_is_one_json_error
description: '- Broken script frontmatter is skipped for feed, publish and `publish --dry-run`.'
date: "2026-12-07"
issue: 01M982A1YVW66PYA62W8A6K42W
---

They do not read scripts of unrendered lessons, so the fixture does not reach the error.
- Broken script frontmatter is skipped for jobs and `voice list`, which never read scripts.
- `voice list` is skipped for the no-tts and yaml-list inputs, because it does not read the config.
