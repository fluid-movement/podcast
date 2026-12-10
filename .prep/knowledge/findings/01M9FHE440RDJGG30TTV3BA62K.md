---
type: finding
title: Checks run
description: Full `uv run pytest -q` gave 247 passed, 6 skipped.
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
---

`go vet` and `go test ./...` in tui pass. The full pytest run took 59 to 64 s on this machine. `tests/test_feed_stateful.py::TestPublishMachine` alone takes about 33 s and this change did not touch it. The new tests add about 1 s.
