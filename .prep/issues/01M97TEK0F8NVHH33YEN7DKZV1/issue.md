---
title: R2 publish secrets in a repo .env instead of global rclone config
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
---

Keep all publish setup inside this repo. The user does not want project setup in the global rclone config (~/.config/rclone/rclone.conf).

- R2 secrets go in `.env` at the repo root: `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`. `.env` is gitignored; a committed `.env.example` lists the keys with empty values and a comment each.
- `podcast publish` reads `.env` (values already set in the process environment win) and hands the credentials to rclone itself, e.g. via `RCLONE_CONFIG_<NAME>_*` environment variables for the subprocess only or an on-the-fly S3 remote with provider Cloudflare and endpoint `https://<account>.r2.cloudflarestorage.com`. No `rclone config` step, no global file written. Secrets never appear in command lines that get logged, in error messages, in `--json` output or in the TUI.
- podcast.yaml `publish.remote` names the bucket (optionally with a sub-path) when R2 credentials are in `.env`. A remote that is a local path or an explicit `name:bucket` rclone remote keeps working (tests use a local folder).
- `podcast check` reports missing R2 keys clearly when publish is configured for R2 (without printing values). `podcast publish` fails with a message naming the missing keys and pointing at the README.
- README "Publish to your phone": replace the rclone config steps with the .env steps.

## Open questions
