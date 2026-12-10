---
type: decision
title: Seed and cap_factor are in Settings
description: '`mx.random.seed(seed)` is still called before the batch, but it is nominal.'
date: "2026-12-10"
issue: 01M9FGY3BEHMTCGFGNXZ9SDB5H
---

A retry still uses `seed+attempt` so RNG state advances.
