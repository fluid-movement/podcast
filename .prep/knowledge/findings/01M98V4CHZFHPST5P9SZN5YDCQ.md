---
type: finding
title: Survivor mutation with a redundant guard
description: Removing only the explicit chapters keys from `feed_keys` in `publish()` does not fail any test.
date: "2026-12-07"
issue: 01M98TYR2GZYNK3SAD11ZZMVC5
---

The loop over item elements adds the same keys, so the guard is redundant. Removing both paths fails `test_live_item_without_mp3_keeps_its_chapters_tag_and_object`.
