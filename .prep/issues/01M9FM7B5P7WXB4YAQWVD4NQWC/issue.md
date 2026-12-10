---
title: TUI follows the render it started, not the first waiting render to start
kind: code
---

## Problem

Since the render queue (01M9FGY5300HGJCG9SD8VP298E), the TUI can start a render while another runs. The new render waits in line, and the TUI follows it once it starts. It recognizes "its" render as the first running job whose id differs from the one it knew at start (`matchPending` in tui/main.go). With other renders also waiting, the first to start may be someone else's, so the TUI can follow the wrong render. The same was true before the queue. The render queue checker raised it, and the implementer judged it beyond that issue.

## Wanted

The TUI follows exactly the render it started. One way: `podcast render` reports its own render id (or queue entry) when it starts, for example in its first `--progress-json` event, and the TUI matches on that id instead of on "a new running job".

## Open questions

- Which id does the CLI report? (The queue file name `<time_ns>-<pid>`, the pid, or the job id that `jobs --json` will show once it runs.)
