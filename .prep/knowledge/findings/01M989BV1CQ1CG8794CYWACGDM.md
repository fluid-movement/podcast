---
type: finding
title: Unmatched scripts are not marked stale
description: An unmatched script (legacy notes hash differs from the notes) is left unchanged.
date: "2026-12-07"
issue: 01M982A248F5FWYZDGNT5VKTNV
---

It then has no `inputs`, so new status does not show it as script-outdated. If you want that preserved, the script could write a deliberately wrong `inputs`. I did not, since the brief only says to write matched scripts.
