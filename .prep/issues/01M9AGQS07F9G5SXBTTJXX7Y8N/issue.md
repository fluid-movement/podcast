---
title: Feed changes reach podcast apps quickly via WebSub
kind: code
---

Podcast apps (Pocket Casts) poll a low-follower feed rarely, so published changes show up hours late. Pocket Casts supports WebSub with Google's hub. The feed names the hub (atom:link rel=hub, https://pubsubhubbub.appspot.com/) and every publish to S3 notifies the hub after feed.xml is live (hub.mode=publish, hub.url=feed URL). A failed notification never fails the publish: the result says it failed. Publishes into a local folder (tests) never notify. Tests never touch the network.

## Open questions
