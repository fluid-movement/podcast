---
type: finding
title: scripts/migrate_once.py change is needed
description: With it reverted, `tests/test_migrate_once.py::test_apply_gives_the_expected_verdicts` fails.
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
---

The script would copy chunks to keys `plan()` never looks up. I kept the change.
