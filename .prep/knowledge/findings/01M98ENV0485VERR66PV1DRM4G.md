---
type: finding
title: Qwen3 Base cloning keeps both reference voices consistent across chunks
description: Five expressive lecturer_male VoiceDesign variants were rendered (base, expressive, storyteller, mentor, radio; out/qwen3-lecturer-variants/). Reference clips voices/lecturer_male and voices/storyteller (cut from lm_storyteller) were cloned with Qwen3 Base over a multi-chunk lecture (out/clone-check/). User judged both consistent and fine for now (2026-12-07); both stay available, chosen per config or lesson.
date: "2026-12-07"
issue: 01M90RK67AANJPZNY3AQSQ4KR1
scope:
  - voices/*
---


