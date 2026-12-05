---
type: finding
title: '`podcast check` without `lessons/`'
description: '`lessons/` is gitignored, so a fresh checkout or worktree has no such folder.'
date: "2026-12-05"
issue: 01M92SFC7P4E9NY6D9Y6CTS980
---

`podcast check` and `podcast status` then crash with FileNotFoundError, because `find_lessons` treats a missing directory as a file. This was already so before my change, and I left it alone. `podcast feed` guards against it and builds an empty feed.
