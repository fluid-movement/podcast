---
type: finding
title: Stale `.pyc` after a same-size mutation
description: Mutating and restoring a file within one second left a stale `.pyc` (`0 if` and `v if` are the same length).
date: "2026-12-10"
issue: 01M9FGY3Z1MRA3HNQF2GAXXFDF
---

Running with `__pycache__` removed fixed it. Delete `__pycache__` when you mutation-test in a loop.
