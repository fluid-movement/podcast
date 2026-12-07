---
type: finding
title: Tests are fast
description: The two ~11 s job tests are gone.
date: "2026-12-07"
issue: 01M982A266H7YWNTN7SNKNSZQA
---

The new subprocess tests use 0.2-0.6 s fake TTS sleeps, and the whole suite runs in about 22 s.
