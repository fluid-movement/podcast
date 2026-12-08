---
type: finding
title: Prefix test needs the prefix folder to exist
description: A local-folder publish with `publish.prefix` refuses when the prefix folder is missing.
date: "2026-12-08"
issue: 01M9AEFYGGG7QETB24H50FERD9
---

That is existing behaviour (`test_missing_prefix_refuses_instead_of_assuming_a_first_publish`), so the prefix test creates the folder first.
