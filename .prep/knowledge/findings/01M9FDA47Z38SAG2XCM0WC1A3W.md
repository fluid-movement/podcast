---
type: finding
title: Runtime
description: The full `uv run pytest` took 62 s on the last run, and 57 to 99 s on earlier runs while I was working.
date: "2026-12-10"
issue: 01M9FCTBZ0RVP2NYR40VZ2XTBK
---

`tests/test_feed_stateful.py::TestPublishMachine` alone takes 33 to 46 s and was not touched, so the variance is machine load. The budget is 60 s, so run it on a quiet machine.
