---
title: Pure assembly and truthful render progress
kind: code
parent: 01M9FGWPHXDWFF8YPMR7FNM9F5
---

## Requirement
Assembly is a pure function of the plan and the chunk cache that returns the episode samples and chapter start times in script order, whatever order chunks were produced in. Render progress counts committed chunks (never a chunk position), identifies lessons by frontmatter id in the log, `jobs --json` and the TUI, and gives an ETA for the active lesson from the wall-clock rate of committed non-cached chunks (checks and retries included). `jobs` reads the lock before the log. cache/tmp is emptied when a render takes the lock.
## Open questions
