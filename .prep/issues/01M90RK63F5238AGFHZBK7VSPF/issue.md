---
title: 'Go TUI wrapper: list lessons, show problems, start renders'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M90RK5TQVQ38H295Y17QAC8V
  - 01M90RK5Y3S9VWXJ0GSEZ7V657
---

A small Go (Bubble Tea) terminal UI that lists lessons with their state and problems and can start script generation or rendering. It calls `podcast status --json`, `podcast check` and `podcast render`; it does not parse lesson files itself, so format rules stay in one place.

## Open questions
