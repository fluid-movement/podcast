---
type: decision
title: Script frontmatter has a fourth field, `writer`
description: The brief says `{id, inputs, body_sha}`, but the "N scripts written with an older prompt or model" notice needs a record of the prompt and model each script was written with.
date: "2026-12-07"
issue: 01M982A22F1WVHSEDP530CAQKQ
scope:
  - src/podcasts/scriptgen.py
  - src/podcasts/project.py
---

I added `writer = sha(prompts/script_writer.md bytes, script.model)`. Scripts without `writer` (legacy or hand-written) are never counted. It is never an input, so it stales nothing.
