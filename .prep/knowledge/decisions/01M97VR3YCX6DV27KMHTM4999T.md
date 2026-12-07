---
type: decision
title: A missing bucket manifest is rebuilt from the live feed.xml, never treated as a first publish
description: Review reproduced re-dating of every episode when .published.json was gone but feed.xml remained. Without a manifest, publish seeds GUID->pubDate from the remote feed.xml; an unparsable feed fails; only when neither exists is it a first publish. A seeded publish prunes nothing because nothing records what publish uploaded.
date: "2026-12-07"
issue: 01M97TEVFG6PTH2EGKHKW1WSEH
---


