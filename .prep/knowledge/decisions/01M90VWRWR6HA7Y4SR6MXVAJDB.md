---
type: decision
title: podcast set edits YAML round-trip (ruamel.yaml) to keep comments
description: podcast.yaml's comments are its documentation and users comment lesson frontmatter, so settings edits from the CLI/TUI must not re-dump YAML with PyYAML (which drops comments). ruamel.yaml round-trip mode keeps comments, key order and formatting; only changed values differ.
date: "2026-12-04"
issue: 01M90SCSK70B1PJYVAFX56YKTJ
---


