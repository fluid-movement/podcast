---
type: decision
title: The live feed.xml is the only published state
description: 'No bucket manifest, no local feed copy, no site/ folder. Publish owns a dedicated bucket prefix. It lists the prefix (rclone lsjson) first: non-zero exit refuses; no feed.xml and no episode objects = first publish; no feed.xml but episode objects = refuse (feed lost). Dates come from the live feed; new items get now + i seconds in series order; refuse if the newest live date is > 1 day in the future. Superseded objects are listed in a namespaced retired element in feed.xml and deleted 7 days later (apps hold cached feeds). Order: upload objects, PUT feed.xml (Cache-Control no-cache), prune expired retired objects. Earlier manifest designs re-dated episodes when state was lost. Design iteration 2026-12-07 rounds 1-3, .prep/local/design/podcast-foundation/ (proposal-r4.md, findings.md); user accepted all recommendations.'
date: "2026-12-07"
scope:
  - src/podcasts/**
supersedes:
  - 01M97T901YMXHHKRJ9HCXF1Q1B
---


