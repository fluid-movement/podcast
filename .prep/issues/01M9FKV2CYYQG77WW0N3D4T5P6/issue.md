---
title: Bring the pytest suite back under its 60 s budget (TestPublishMachine)
kind: code
---

## Problem

AGENTS.md sets a 60 s budget for `uv run pytest`. On 2026-12-10, every full run took 61-71 s (284 passed, 6 skipped at 61ea95e). The cause is one test that already existed: `tests/test_feed_stateful.py::TestPublishMachine`, a hypothesis state machine. It took 31-40 s on its own, and 31 s on the pre-change baseline. The other tests together take about 25-30 s.

## Wanted

The full suite runs at or under 60 s on this machine. The state machine still finds the publishing bugs it exists for. Options to weigh: fewer examples or shorter step sequences in the default run, with the long run kept behind an opt-in marker or environment variable; or a faster model of the feed under test.

## Open questions

- What should the default run keep, and does the long run go in a separate command?
