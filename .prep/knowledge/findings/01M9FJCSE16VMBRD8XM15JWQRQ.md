---
type: finding
title: My first crash test ran the real `claude`
description: '`monkeypatch.undo()` in a test also undid the `subprocess.run` fake, so `claude -p` was called.'
date: "2026-12-10"
issue: 01M9FGY4GV1MF6V3T7SPZ67E9E
---

It failed immediately because the prompt file was missing in the temp project, and nothing was written. I fixed the test to restore only `Path.write_text`. The final test is clean.
