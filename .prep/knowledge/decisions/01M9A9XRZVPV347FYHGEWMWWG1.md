---
type: decision
title: Podcast is hosted on the Hetzner VPS via Coolify, not R2
description: 'User decided 2026-12-08 after weighing options: R2''s r2.dev URL is dev-only (rate-limited) and ties subscriber URLs to the bucket; an R2 custom domain needs the domain''s DNS on Cloudflare (partial/subdomain setups need Business/Enterprise), and the user keeps DNS for their .de domain at Hetzner. A redirect app to presigned R2 URLs was rejected as extra moving parts with uncertain Apple validation. The feed and audio are served as static files from a Coolify resource on the user''s own subdomain; the VPS has ample disk and traffic for a personal podcast.'
date: "2026-12-08"
scope:
  - '**'
supersedes:
  - 01M92SFFNRYVFTQR52ZEEBNAA8
---


