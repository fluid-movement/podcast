---
title: TUI shows and attaches to any running render
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M9180Q42T5P9PA087C9Q3HED
---

The TUI polls podcast jobs --json (about once a second) so render progress survives quitting and reopening the TUI and includes renders started elsewhere (agents, shell). The lesson list shows a live badge on lessons being rendered (e.g. rendering 23/47 ~6m); a jobs view lists running and recent jobs; the render view can attach to any running job (progress bar, log tail) and cancel it via podcast cancel, asking for confirmation when the job was not started from this TUI session. Starting a render of a lesson that is already rendering shows the refusal and offers to attach instead. The TUI still reads no project files itself.

## Open questions
