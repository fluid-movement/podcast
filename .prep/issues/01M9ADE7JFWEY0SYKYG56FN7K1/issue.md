---
title: Publish to any S3-compatible storage (self-hosted Garage); generic S3_* keys in .env
kind: code
---

## Requirement

Publish targets any S3-compatible storage, not only Cloudflare R2. The user now hosts the podcast on a self-hosted Garage service (Coolify on their Hetzner VPS): S3 API at https://s3.fluid-movement.de, bucket `podcast.fluid-movement.de` served as a website at https://podcast.fluid-movement.de. A manual rclone test (provider Other, region garage) confirmed upload, audio/mpeg content type, HEAD and 206 byte ranges.

.env keys are renamed to generic ones: S3_URL (https://<host>/<bucket>, path style, bucket = the single path segment; any host), PUBLIC_URL (https), S3_ACCESS_KEY_ID, S3_SECRET_ACCESS_KEY, and optional S3_REGION (Garage needs `garage`; omitted = rclone's default). The rclone remote uses provider Other and the region when set. Old R2_* keys are no longer read; when any R2_* key is set and the new keys are missing, check/publish say which new key replaces it. The internal PODCAST_PUBLISH_DIR test target stays (with PUBLIC_URL).

podcast check keeps naming problems by key only, never values. README "Publish to your phone" and .env.example describe the Garage/any-S3 setup instead of R2.

## Open questions
