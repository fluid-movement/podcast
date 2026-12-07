---
type: decision
title: Published state lives in the bucket and is written only after a successful upload
description: 'Probe showed deleting site/ or publishing from another machine reshuffled all pubDates, and a preview build fixed dates before any upload. The bucket''s manifest (pubDate and published audio file per GUID) is the source of truth: publish fetches it first, assigns dates for new episodes, and uploads the updated manifest after feed.xml. podcast feed (preview) never records dates. Batch ordering by series/episode number is kept.'
date: "2026-12-07"
scope:
  - src/podcasts/feed.py
supersedes:
  - 01M92STPWWMHX31QRMMTD2EXHD
---


