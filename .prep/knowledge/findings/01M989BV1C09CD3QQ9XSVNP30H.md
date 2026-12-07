---
type: finding
title: Pyc staleness when mutating
description: When mutating a same-size copy of the script within the same second, `scripts/__pycache__` held a stale pyc.
date: "2026-12-07"
issue: 01M982A248F5FWYZDGNT5VKTNV
---

This briefly gave a false failure. I deleted it before each mutation run. It is gitignored.
