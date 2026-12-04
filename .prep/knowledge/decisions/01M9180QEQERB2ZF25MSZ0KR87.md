---
type: decision
title: Render progress is recorded by the pipeline, not streamed to one viewer
description: 'User requirement: a render''s progress must be visible in the TUI even after the TUI is quit and reopened, and for renders started by agents. So every render writes a job record and log under build/jobs/, exposed through podcast jobs --json and podcast cancel; front ends poll the CLI instead of owning the render process.'
date: "2026-12-04"
issue: 01M9180Q42T5P9PA087C9Q3HED
---


