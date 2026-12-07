---
type: decision
title: Publish keeps dates of episodes already in the live feed but missing from the manifest
description: A publish that fails after feed.xml was uploaded must not re-date those episodes next time
date: "2026-12-07"
issue: 01M97TEVK5YHC2YBT08CEAACQX
---

Stateful suite found: feed uploaded, manifest upload failed; next publish gave the new episodes a new pubDate. Publish now also reads the live feed.xml and uses its dates for GUIDs the manifest lacks (audio unknown, so nothing extra is pruned).
