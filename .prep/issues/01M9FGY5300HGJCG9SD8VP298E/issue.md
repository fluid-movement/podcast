---
title: 'Render queue: a second render waits in line'
kind: code
parent: 01M9FGWPHXDWFF8YPMR7FNM9F5
depends_on:
  - 01M9FGY3Z1MRA3HNQF2GAXXFDF
---

## Requirement
A `podcast render` that finds the render lock held registers in a machine-wide queue and waits, saying so (and emitting a `queued` event with --progress-json); the oldest live waiter takes the lock next and renders its own lessons, from any project root. A waiter that dies leaves the queue without blocking it. `podcast cancel` stops every waiter and then the running render. `jobs --json` lists the waiting renders' lessons as waiting. The TUI no longer refuses to start a render while one runs: it starts it, shows it waiting, and follows it when it begins.
## Open questions
