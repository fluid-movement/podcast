---
type: finding
title: TUI `known = jobs[0].ID` being a "queued-..." id is harmless
description: When nothing runs and waiters exist, `jobs[0]` is a waiting row, so `known` is its "queued-<stem>" id.
date: "2026-12-10"
issue: 01M9FGY5300HGJCG9SD8VP298E
---

`matchPending` only compares against running jobs, whose ids are timestamps and so never equal a "queued-" id. The TUI therefore follows the first render that starts running. If that is another waiter ahead of ours, it follows the wrong one; that was already true when `known` was a running job's id, because matching is by "a running job other than the one known". Fixing it would need the CLI to report the starter's render id, which is beyond this issue, so I left it.
