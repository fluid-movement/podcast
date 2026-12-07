# Audio lessons

Turn markdown lesson notes into podcast episodes, with text-to-speech running locally on Apple Silicon.

```
lessons/<series>/NN-name.md          your notes (outline or article) + frontmatter
        │  podcast script            Claude (claude -p) writes a script for listening
        ▼
lessons/<series>/NN-name.script.md   spoken script: ## chapters, paragraphs, [pause 4s]
        │  podcast render            Qwen3-TTS clones voices/<voice>.wav per paragraph,
        ▼                            Whisper re-checks each chunk, ffmpeg assembles
episodes/<series>__NN-name.<plan12>.mp3   -16 LUFS, one chapter per section; chunks cached in cache/chunks/
```

## Setup

Needs macOS on Apple Silicon, [uv](https://docs.astral.sh/uv/), ffmpeg, [just](https://just.systems),
the `claude` CLI (writes the scripts) and optionally `awake` (keeps the Mac awake while rendering) and `rclone` (only to publish; `just check-tools`).

```
just setup        # Python deps, `podcast` on your PATH, the podcast-lesson agent skill
```

Models (several GB) download from Hugging Face on first use.

## Use

```
podcast status                          # every lesson and what it needs
podcast check lessons/elasticsearch     # validate frontmatter, scripts, voices
podcast render lessons/elasticsearch    # write missing scripts, render, skip what's done
podcast script <file>                   # write missing scripts and those whose notes changed
podcast script <file> --force           # rewrite a script anyway (hand edits kept as .prev)
podcast voice add <name> <clip.wav>     # save a reference voice (cut at a sentence end)
just tui                                # terminal UI over all of the above
```

Or ask Claude Code to plan a series: the `podcast-lesson` skill asks what you know, writes a series
plan and lesson notes, validates them and starts the render.

Rendering is cached per paragraph: edit a sentence in a script and only that paragraph is re-rendered.

## Publish to your phone

`podcast publish` builds one podcast feed for all lessons and uploads it to a public Cloudflare R2
bucket with rclone. No server runs anywhere; R2 serves static files. Your podcast app subscribes to
the feed URL and keeps its own per-episode position and Up Next queue.

```
podcast feed       # build site/ (feed.xml, MP3s, cover) offline; only up-to-date lessons are included
podcast publish    # upload: MP3s and cover, feed.xml, manifest, then prune; also `just publish`
```

In the TUI press `p` to publish. Publish is explicit: rendering never uploads.

One-time setup:

1. Create a free [Cloudflare](https://dash.cloudflare.com) account and open **R2 Object Storage**
   (it asks for a payment method; the free tier covers a few GB).
2. Create a bucket, e.g. `lessons`.
3. Bucket **Settings > Public access > R2.dev subdomain > Allow Access**. Copy the public URL
   (`https://pub-<id>.r2.dev`). It is the `base_url`.
4. R2 **Manage API tokens > Create API token**, permission *Object Read & Write*, limited to that
   bucket. Note the access key id, secret access key and the account's S3 endpoint
   (`https://<account-id>.r2.cloudflarestorage.com`).
5. Install rclone (`brew install rclone`). Copy `.env.example` to `.env` in the repo root and fill in
   `R2_ACCOUNT_ID` (the account id from the endpoint), `R2_ACCESS_KEY_ID` and `R2_SECRET_ACCESS_KEY`.
   `.env` is gitignored. There is no `rclone config` step: `podcast publish` hands these keys to rclone
   for that run only and never writes `~/.config/rclone`. Bucket creation is turned off for that
   remote, since a token limited to one bucket cannot create buckets.
6. Fill the `publish:` block in `podcast.yaml`:

   ```yaml
   publish:
     remote: lessons                       # bucket name (a sub-path like lessons/feed works too); keys come from .env
     base_url: https://pub-<id>.r2.dev     # public URL of that bucket/path
     title: Audio Lessons                  # optional; also printed on the generated cover
     description: Audio lessons generated from my own notes.
     author: Me                            # optional; defaults to audio.artist
     cover: null                           # optional square image (1400x1400+); else generated
   ```

   `podcast check` validates these keys. A lesson may set `description:` in its frontmatter; without
   it the episode description lists the script's chapter headings.
   An rclone remote you configured yourself (`remote: r2:lessons`) also works and then needs no `.env` keys.
7. `podcast publish`, then in Pocket Casts: **Discover > search field > paste
   `<base_url>/feed.xml`** (or Profile > Settings > Import / add by URL) and subscribe. Any other
   podcast app that takes a feed URL works the same way.

How it behaves: episodes are `<series> <n>: <title>`; the GUID is series plus lesson file name, so a
re-render replaces the episode. The audio file name carries a content hash, so apps fetch the new
audio after a re-render. The first publish date of each episode is kept in a manifest,
`.published.json`, next to `feed.xml` in the bucket (per GUID: pubDate and the published audio file,
plus the cover file). Publish fetches it first, so deleting `site/` or publishing from another
machine keeps every date; `podcast feed` is only a preview and never records dates. `site/` keeps a
cached copy of the manifest for `podcast publish --dry-run --json`, which lists new, changed
(different audio than published) and removed episodes offline without uploading.

Publish is safe to repeat. Order: audio and cover, `feed.xml`, the manifest, then pruning: files the
previous manifest listed that the new one does not (superseded MP3s, old covers, deleted lessons) are
deleted from the bucket. Files publish never uploaded are never deleted. Only the MP3s the feed uses,
the cover, `feed.xml` and the manifest are uploaded; stray files in `site/` are ignored. A second
`feed` or `publish` while one runs fails with "publish already running".
A lesson's `id` is its feed GUID, so renaming its notes or moving them to another series keeps the
episode; deleting the notes removes it at the next publish.

## Lesson notes

```markdown
---
id: elasticsearch-02-mappings          # required, unique, never changes: feed GUID and MP3 name
title: "Mappings and analyzers"        # required
series: Elasticsearch                  # defaults to the folder name
episode: 2
length: 15min                          # overrides podcast.yaml
audience: "Backend dev, knows SQL"
prompt: |                              # instructions for the script writer
  Compare to SQL schemas. End by teasing episode 3.
pronounce:                             # spoken forms, on top of pronunciations.yaml
  _mapping: underscore mapping
---

## Notes in any shape: bullets, prose, code snippets
```

Any setting in `podcast.yaml` (voice, tts, check, audio, script) can be overridden per lesson.

The `id` is a readable slug (lowercase letters, digits, hyphens). `check`, `script` and `render` refuse
a lesson without one and print the exact `id:` line to paste; the CLI never writes your notes. The id
survives renames, series moves and editor saves, and names the MP3 (`episodes/<id>.<plan12>.mp3`).
`podcast check` reports duplicate ids, naming both notes files.

The script (`<name>.script.md`) carries app-owned frontmatter `id`, `inputs`, `body_sha` and `writer`;
it is paired with its notes by `id`, so moving notes keeps its script. A script is outdated only when
what Claude is given changes: the notes body, the lesson's `prompt`, `audience` or `length` (not the
title, series or episode number). Changing the prompt file or model does not outdate scripts: `status`
and `check` show one notice with the count. Pin `script.model` in `podcast.yaml` (`check` warns when it
is unset). Rewriting a script you edited by hand refuses without `--force`, and with `--force` the old
file is kept as `<name>.script.md.prev`; `status` marks such scripts "hand-edited". `status` writes nothing.

## Layout

| Path | What |
|---|---|
| `podcast.yaml` | project defaults |
| `pronunciations.yaml` | spoken replacements applied before TTS |
| `prompts/script_writer.md` | how scripts are written (shared by the CLI and the skill) |
| `voices/` | reference voices: `<name>.wav` + exact transcript `<name>.txt` |
| `lessons/` | notes and scripts (versioned) |
| `episodes/`, `build/` | generated audio and chunk cache (not versioned) |
| `site/` | built podcast feed, MP3s and cover for upload (not versioned) |
| `skills/podcast-lesson/` | Claude Code skill |
| `tui/` | Go terminal UI |
| `scripts/` | model comparison: renders a sample with every candidate model into `out/` |

## Tests

`uv run pytest` runs everything in about a minute, including a model-based test of render, feed and publish
(`tests/test_feed_stateful.py`: random action sequences against a fake project and a local rclone folder).
For a long soak of that test: `PODCAST_SOAK=1 uv run pytest tests/test_feed_stateful.py`
(tune with `PODCAST_SOAK_EXAMPLES`, default 200, and `PODCAST_SOAK_STEPS`, default 40).
