---
type: decision
title: Bucket file names use the slugged lesson name; GUIDs keep the raw file stem
description: 'Raw lesson file names (spaces, ?, #, non-ASCII) made broken or ambiguous object keys. The site/object key is episodes/<series-slug>/<_slug(stem)>-<digest>.mp3 and URLs are percent-encoded; the GUID stays <series-slug>/<raw stem> so existing episode identity does not change. Lessons whose slugged names clash in a series are reported as a ''feed file name'' collision.'
date: "2026-12-07"
issue: 01M97TENZG0R4K90CHZX640YQK
---


