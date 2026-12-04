---
title: 'Go TUI: the user''s interface to the pipeline'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M90RK5TQVQ38H295Y17QAC8V
  - 01M90RK5Y3S9VWXJ0GSEZ7V657
  - 01M90SCSK70B1PJYVAFX56YKTJ
---

The Go (Bubble Tea) TUI is the main way the user works with the pipeline. It lists lessons with their state (ready to voice or not) and frontmatter problems; shows the effective settings a lesson would render with and where each comes from (project default or lesson frontmatter); lets the user change settings; previews voices (render a short sample, play it); and starts script generation and renders, showing a progress bar while rendering (roughly accurate is enough). It never parses lesson files itself: everything goes through the podcast CLI's machine interface (status/check/config --json, set, voice list --json, preview, render --progress-json).

## Open questions
