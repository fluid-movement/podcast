---
type: decision
title: An episode stays in the feed until its lesson is deleted
description: Probe and review showed that editing notes or changing a global setting (voice, tts, audio, pronunciations) made lessons outdated and a publish dropped them, possibly emptying the feed and losing play state in apps. The feed includes every lesson whose MP3 exists, outdated or not, with its current MP3; re-rendering swaps the audio under the same GUID. Only removing the lesson (its notes) removes the episode.
date: "2026-12-07"
scope:
  - src/podcasts/feed.py
---


