---
title: 'TUI layout fits the terminal: source column, scrolling, footer'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Found by running the TUI in a real terminal pane (~80 columns): the detail view's fixed 60-char value column pushes the source (lesson/default) off-screen; views taller than the terminal lose their title and first rows with no way to scroll; the key-hint footer is truncated. The layout must adapt to the terminal size: source shown before the value, values truncated to the available width, lists scroll within the window keeping title and footer visible, footer wraps.

## Open questions
