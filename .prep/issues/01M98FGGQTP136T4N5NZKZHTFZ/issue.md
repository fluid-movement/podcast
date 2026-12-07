---
title: 'Publish target lives in .env: R2_S3_URL and R2_PUBLIC_URL, optional publish.prefix'
kind: code
---

## Requirement

Account-specific publish settings move out of the tracked podcast.yaml into the gitignored .env, so no bucket name, account id or public URL is ever committed.

.env holds four keys: R2_S3_URL (the bucket's S3 API URL as Cloudflare shows it, https://<account-id>.r2.cloudflarestorage.com/<bucket>; account id and bucket are parsed from it), R2_PUBLIC_URL (the bucket's public URL, e.g. https://pub-<id>.r2.dev), R2_ACCESS_KEY_ID and R2_SECRET_ACCESS_KEY. R2_ACCOUNT_ID is removed. Values in the process environment still win over .env.

podcast.yaml's publish block keeps title, description, author and cover, and gains an optional prefix (a sub-path inside the bucket, e.g. e2e). The objects go to <bucket>/<prefix> and the feed URL is R2_PUBLIC_URL/<prefix>/feed.xml. publish.remote and publish.base_url are removed; podcast check reports them as unknown settings. Support for a self-configured rclone remote or local folder as a user setting is dropped; tests may keep an internal local-folder target.

podcast check reports a missing or malformed R2_S3_URL / R2_PUBLIC_URL by key name only, never the value. README "Publish to your phone" and .env.example describe the new setup; the TUI shows nothing account-specific it did not before.

## Open questions
