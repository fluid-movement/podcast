---
type: finding
title: 'Pocket Casts: live publish test of create, change and delete'
description: '2026-12-08 live test with a throwaway episode. Create: Pocket Casts kept serving a cached feed (unfollow/refollow did not help) until the feed was re-added; then new episodes arrived. Change: re-render keeps guid, title, date and (rounded) duration, so only the enclosure URL changes and nothing visible shows the update in the app; to test, also change the title. Delete: publish --remove at 10:03Z, gone from Pocket Casts within minutes. Google''s WebSub hub answered 503 once during a publish and accepted a retry 10 s later; its topic page (pubsubhubbub.appspot.com/topic-details?hub.url=<feed>) showed no subscriber fetches during the test, so it is not confirmed that Pocket Casts subscribes via WebSub for self-added feeds.'
date: "2026-12-08"
issue: 01M9AGQS07F9G5SXBTTJXX7Y8N
---


