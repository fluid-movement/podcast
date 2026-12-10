---
type: decision
title: One rendering process per machine; a second render waits in line
description: 'Still one render process and one TTS model in memory per machine (memory bound), but a podcast render that finds the lock held registers in ~/.cache/podcast/queue (a flock-held file) and waits; the oldest live waiter takes the lock next and renders its own lessons, from any project root. A queued render is a live process, so nothing is lost when a render crashes and the caller keeps its exit code; cancel kills all waiters, then the holder. Reason: user wants parallel work and a second render (TUI plus agent) to queue instead of failing; design-iteration rounds 1-2 (/Users/andre/coding/apps/podcasts/.prep/local/design/parallel-render) showed a coordinator-owned queue folder loses requests on crash and cancel races.'
date: "2026-12-10"
issue: 01M9FGWPHXDWFF8YPMR7FNM9F5
supersedes:
  - 01M9823NJ40NZQDCFTBQ99QQ5Z
---


