---
type: decision
title: Script pairing
description: "1."
date: "2026-12-07"
issue: 01M982A22F1WVHSEDP530CAQKQ
scope:
  - src/podcasts/project.py (`Lesson.script_path`)
---

The sibling `<stem>.script.md` is used if it carries the lesson's id.
2. Otherwise any `*.script.md` under `lessons/` carrying the id.
3. Otherwise the sibling path, used as a fallback and as the place to write a new script.
