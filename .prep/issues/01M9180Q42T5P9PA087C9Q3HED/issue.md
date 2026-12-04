---
title: Render jobs record their progress; podcast jobs and cancel
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Every podcast render, however it was started (TUI, agent, skill, shell), records a job in build/jobs/<job-id>.json, updated on every progress event: job id, pid, lessons, current lesson, chunk n of N, current section, started/updated times, state (running, done, failed, cancelled), and writes its full log to build/jobs/<job-id>.log. Readers detect crashed jobs: a running record whose process is gone is reported as failed. podcast jobs [--json] lists running and recent jobs with progress, an ETA and the last log lines; podcast cancel <job-id> stops a render (including one started by an agent) and marks it cancelled. A render of a lesson that another running job is already rendering is refused with a message naming that job; different lessons may render in parallel. Finished job records older than a few days are pruned.

## Open questions
