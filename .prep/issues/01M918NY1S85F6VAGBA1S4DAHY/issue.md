---
title: Renders survive losing their terminal or output pipe
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Found in the TUI review: when whatever started a render goes away (the TUI quits, an agent's shell or a terminal closes), the render dies on Broken pipe or SIGHUP, and its job reads as failed. Since progress is tracked in the job record, a render must keep running: writes to a closed stdout/stderr are dropped (the job log still gets everything), SIGHUP is ignored; podcast cancel (SIGTERM) still stops it.

## Open questions
