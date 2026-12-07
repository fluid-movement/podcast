---
title: 'Safe repeatable publish: bucket manifest, pruning, lock, verified copies, clean errors'
kind: code
parent: 01M90RJN09JVD7BQ97V0GZQVV9
depends_on:
  - 01M97TENZG0R4K90CHZX640YQK
  - 01M97TEK0F8NVHH33YEN7DKZV1
---

`podcast publish` must be safe to run any time, repeatedly, and leave bucket and feed consistent. Decisions in knowledge: published state lives in the bucket and is written only after a successful upload; publish prunes only files it uploaded itself, after the feed. A bug probe (2026-12-07) reproduced the problems listed here.

- Published manifest in the bucket (e.g. `.published.json` next to feed.xml, not served as an episode): per GUID the pubDate and the published audio file name; also the cover file name. Publish fetches it first (missing = first publish), uses it for dates, and uploads the updated manifest after feed.xml. A local cache copy may be kept in site/ for offline status. Deleting site/ or publishing from another machine must keep every existing pubDate. `podcast feed` (preview) never records dates. New episodes in one publish keep the consecutive-seconds ordering by series and episode number.
- Malformed manifest (wrong types, unparsable or naive dates): a clear error naming the file and what is wrong, no traceback.
- Order: audio and cover, then feed.xml, then the manifest, then prune. Prune deletes only remote files the previous manifest lists and the new one does not use. Files publish never uploaded are never deleted. A failure at any step leaves the previously live feed pointing at files that exist.
- Only intended files are uploaded: episode MP3s the feed uses, the cover, feed.xml, the manifest. Never `.DS_Store`, `cover.tmp` or other stray files in site/.
- site/ copies are atomic (temp file + rename) and verified: a site file whose size/hash does not match its name's content hash is replaced. The hash and size in the feed come from the bytes actually copied, so a render finishing during a publish cannot put new audio under an old name.
- Only one feed build/publish at a time: a lock (e.g. a lock file in site/ with OS-level locking) makes a second concurrent run fail fast with a clear "publish already running" message.
- Every expected failure in `podcast feed`/`publish` (setup, rclone, ffprobe, manifest, lock) is a clean one-line-plus-detail error; with `--json` the error is JSON, never a traceback.
- `podcast publish --json` reports episodes, new episodes, updated episodes, pruned files and the feed URL. A way to see unpublished changes without uploading (e.g. `podcast publish --dry-run --json` or a field in `podcast status --json`): which episodes are new, changed (different audio than published) or removed compared to the last published manifest (cached locally; offline is fine).
- README: document pruning, the manifest, and that renaming a lesson makes a new episode.

## Open questions
