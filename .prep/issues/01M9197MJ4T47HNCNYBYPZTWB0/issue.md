---
title: TUI clips styled text without breaking escape sequences
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Found in a real terminal pane: the attach view clipped the progress bar line by rune count, cutting inside ANSI colour escape sequences and garbling the bar and the text after it. Clipping must be ANSI-aware, and the bar gets its own line.

## Open questions
