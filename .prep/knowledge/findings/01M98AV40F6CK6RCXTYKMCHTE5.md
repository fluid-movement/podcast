---
type: finding
title: rclone behaviour (v1.76 on a local folder)
description: '- `lsjson` of a missing directory exits 3.'
date: "2026-12-07"
issue: 01M982A27ZQJ5D69YY485ST7GF
---

`deletefile` of a missing object exits 4.
- Publish refuses on every non-zero lsjson exit, as the brief says (this is covered by a test with a missing folder).
