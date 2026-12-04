---
type: decision
title: Long-running scripts keep the Mac awake via awake run
description: 'The user''s Claude hooks only hold the Mac awake during an active turn, so background renders could be interrupted by sleep. Rendering and other long scripts wrap themselves with awake run (exits when the process does). User requirement: the Mac should stay awake while scripts run.'
date: "2026-12-04"
scope:
  - '**'
---


