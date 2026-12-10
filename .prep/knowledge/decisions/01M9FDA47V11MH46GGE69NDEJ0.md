---
type: decision
title: Number normalisation
description: '`_words` does the following: - It strips thousands commas in `400,000`.'
date: "2026-12-10"
issue: 01M9FCTBZ0RVP2NYR40VZ2XTBK
scope:
  - src/podcasts/stt.py
---

- It converts runs of spelled-out English numbers to digits, including the "and" in "one hundred and five". It handles units, teens, tens, hundred, thousand, million and billion. "twenty twenty four" becomes `20 24`.
- It splits letter+digit tokens, so `BM25` becomes `bm 25`.
- It merges digit groups like `400 000` into `400000`.
- It joins runs of two or more single letters, so `b m` becomes `bm`. "a" and "i" are excluded, so the article does not glue onto neighbours.
`word_error_rate` also forgives a diff block whose joined words are equal on both sides (`data base` vs `database`). No new dependencies.
