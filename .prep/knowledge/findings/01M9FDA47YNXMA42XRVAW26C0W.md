---
type: finding
title: Hardcoded plan hash in test_migrate_once
description: '`test_id_already_added_to_a_legacy_script_does_not_unmatch_its_mp3` hardcoded the MP3 name `kafka-01-c.3d3aa01c448c.mp3`.'
date: "2026-12-10"
issue: 01M9FCTBZ0RVP2NYR40VZ2XTBK
---

The new key changes it to `4b22be4a286e`, so I updated the test. It is expected fallout of the key change.
