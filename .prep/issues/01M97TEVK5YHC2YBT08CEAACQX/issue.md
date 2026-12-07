---
title: Stateful test suite for render, feed and publish
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M97TEVFG6PTH2EGKHKW1WSEH
  - 01M97TEVH9158MN1DFBTHRRQ25
---

Prove the render -> feed -> publish system stays consistent under any sequence of user actions, with a stateful (model-based) test suite, so bugs like the ones a probe found on 2026-12-07 cannot come back unnoticed.

- Use Hypothesis stateful testing (RuleBasedStateMachine) against a fake project in a temp dir: fake renders (ffmpeg-made or fixture MP3s plus the stamp the code expects; no TTS model, no Claude), a local folder as the rclone destination (real rclone), no network.
- Rules (actions) at least: add lesson, edit notes body, edit feed-only frontmatter (description), change a global audio setting, render one lesson, render all outdated, delete a lesson, delete site/, `podcast feed` preview, publish, publish whose upload fails partway (inject failure after the audio step and after the feed step), stray file appears in site/.
- Invariants checked after every step: feed.xml is well-formed RSS with the itunes namespace; every enclosure URL in the remote feed resolves to a remote file with the stated byte length; an episode leaves the remote feed only after its lesson was deleted and a publish succeeded; GUID and pubDate of an episode never change once published; after a successful publish the remote holds exactly the files the manifest lists (plus nothing publish did not upload); a failed publish leaves the previous remote feed valid; no publish ever produces a traceback.
- Regression tests for each probe finding that the stateful suite does not naturally cover (duplicate GUIDs reported by check, URL encoding, control characters, malformed manifest, concurrent publish lock, render stamp race).
- At least one test runs real ffprobe on a real MP3 (no stub).
- The suite runs in `uv run pytest` in reasonable time (a bounded number of examples locally; document how to run a longer soak, e.g. an env var or pytest option for max_examples).

## Open questions
