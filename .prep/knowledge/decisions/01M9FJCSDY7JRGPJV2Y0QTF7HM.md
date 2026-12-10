---
type: decision
title: '`tts.max_batch` is a feed-only setting in the plan-hash test'
description: It does not change the plan hash, so the test that requires every `tts.*` key to be covered lists it with the settings that leave audio unchanged.
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
scope:
  - tests/test_render_plan.py
---


