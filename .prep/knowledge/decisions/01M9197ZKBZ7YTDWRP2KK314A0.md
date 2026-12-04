---
type: decision
title: Renders outlive whoever started them
description: 'Because progress lives in job records (podcast jobs), a render must not depend on its starter: the TUI starts renders detached (own session, stdio to /dev/null) and follows them by polling, and render itself ignores SIGHUP and drops writes to a closed stdout/stderr. Only podcast cancel (SIGTERM) stops a render. Found when quitting the TUI killed its render via Broken pipe.'
date: "2026-12-04"
scope:
  - '**'
---


