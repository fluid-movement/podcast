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
just setup        # Python deps and `podcast` on your PATH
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

Or ask Claude Code, started in this repo, to plan a series: the project's `podcast-lesson` skill asks what you know, writes a series
plan and lesson notes, validates them and starts the render.

Rendering is cached per paragraph: edit a sentence in a script and only that paragraph is re-rendered.

## Publish to your phone

`podcast publish` puts one podcast feed for all lessons into an S3-compatible bucket with rclone; the
bucket is served as a static website. The setup below uses [Garage](https://garagehq.deuxfleurs.fr)
on a server running Coolify; any S3 storage with a public URL works. Your podcast app subscribes to
the feed URL and keeps its own per-episode position and Up Next queue.

```
podcast publish --dry-run   # what would change against the live feed (needs the bucket; offline is an error)
podcast publish             # upload new audio and the cover, replace feed.xml, prune; also `just publish`
podcast publish --remove    # also remove live episodes whose lesson is gone
```

In the TUI press `p` to publish (it asks first when episodes would be removed and then passes `--remove`).
Publish is explicit: rendering never uploads.

One-time setup:

1. DNS: two `A` records pointing at the server, e.g. `s3.example.de` (uploads) and
   `podcast.example.de` (the public feed and audio).
2. Coolify: **New Resource > Service > Garage**. Under Environment Variables set
   `GARAGE_DEFAULT_BUCKET` to the public domain (`podcast.example.de`): Garage serves a bucket as a
   website only under a domain equal to its name. In the service configuration set **S3 API URL** to
   `https://s3.example.de` and **Web URL** to `https://podcast.example.de`, then deploy.
3. Once, on the server (the image has no shell, so use `docker exec`):

   ```sh
   G="docker exec <garage-container> /garage"
   $G bucket website --allow podcast.example.de
   $G bucket info podcast.example.de     # website enabled; the default key has read/write
   ```

   The upload key is the template's default key: `SERVICE_USER_GARAGE` (key id) and
   `SERVICE_PASSWORD_64_GARAGE` (secret) in the service's environment variables.
4. Check that the website serves byte ranges (podcast apps seek with them): after the first publish,
   `curl -sI -r 0-1 https://podcast.example.de/feed.xml` answers `206`.
5. Install rclone (`brew install rclone`). Copy `.env.example` to `.env` in the repo root and fill in
   `S3_URL` (`https://s3.example.de/podcast.example.de`: the S3 endpoint, then the bucket),
   `PUBLIC_URL` (`https://podcast.example.de`), `S3_ACCESS_KEY_ID`, `S3_SECRET_ACCESS_KEY` and
   `S3_REGION=garage` (Garage rejects any other region). Everything that names your server or bucket
   lives in the gitignored `.env`, never in `podcast.yaml`. There is no `rclone config` step:
   `podcast publish` hands these values to rclone for that run only and never writes
   `~/.config/rclone`. Bucket creation is turned off, since a key limited to one bucket cannot create
   buckets.
6. Optionally adjust the `publish:` block in `podcast.yaml`:

   ```yaml
   publish:
     prefix: null                          # optional sub-path in the bucket, e.g. feed; null = bucket root
     title: Audio Lessons                  # optional; also printed on the generated cover
     description: Audio lessons generated from my own notes.
     author: Me                            # optional; defaults to audio.artist
     cover: null                           # optional square image (1400x1400+); else generated
   ```

   `podcast check` validates these settings and the `.env` keys (by name; values are never printed).
   A lesson may set `description:` in its frontmatter; without it the episode description lists the
   script's chapter headings.
7. `podcast publish`, then in Pocket Casts: **Discover > search field > paste
   `<PUBLIC_URL>[/<prefix>]/feed.xml`** (or Profile > Settings > Import / add by URL) and subscribe. Any other
   podcast app that takes a feed URL works the same way.

How it behaves: episodes are `<series> <n>: <title>`; the GUID is the lesson's `id`, so a re-render
replaces the episode and renaming or moving its notes keeps it. The audio file name carries a content
hash (`episodes/<id>.<plan12>.mp3`), so apps fetch the new audio after a re-render. Every lesson with an
MP3 is in the feed with its current MP3, even an outdated or never published one. A live lesson without
an MP3 keeps its live item.

**The live `feed.xml` is the only published state.** There is no manifest in the bucket, no local feed
copy and no `site/` folder; audio is uploaded straight from `episodes/`. Publish owns the bucket prefix
in `.env` plus `publish.prefix` (use a bucket or a sub-path used by nothing else). Order of a publish:

1. Take a machine-wide lock for that bucket and prefix; a second publish fails with "publish already running".
2. Refuse on `podcast check` problems or duplicate ids.
3. `rclone lsjson` the prefix. A failure refuses. No `feed.xml` and no episode objects: first publish.
   No `feed.xml` but episode objects present: refuse ("feed lost"; restore `feed.xml`, or delete everything
   under the prefix). Otherwise `feed.xml` is fetched and parsed; an unparsable feed refuses.
4. Build the items. Dates of live episodes come from the live feed and never change; new episodes get
   now + i seconds in series order. Refuse if the newest live date is more than a day ahead of the clock.
   Live episodes whose lesson is gone are listed and refuse the publish unless you pass `--remove`.
5. Upload the missing objects (audio, cover), then PUT `feed.xml` with `Cache-Control: no-cache`. On a
   first publish an empty feed goes up first, so an interruption never leaves audio without a feed.
6. Delete every object under the prefix that neither the feed nor a retired entry younger than 7 days
   references. Objects the new feed stops using (old audio, old cover) are listed in `feed.xml` in a
   `<pub:retired key= at=>` element and deleted 7 days later, because apps keep cached feeds.

Interrupted at any point, either the previous or the new feed is live and complete, and the next publish
repairs what was left behind. `publish --dry-run --json` prints `new`, `changed` (with `fields`: audio, title,
description, episode), `removed` and `feed` (changed channel fields such as `cover`) against the live feed.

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
| `.claude/skills/podcast-lesson/` | Claude Code skill (project-only) |
| `tui/` | Go terminal UI |
| `scripts/` | model comparison: renders a sample with every candidate model into `out/` |

## Tests

`uv run pytest` runs everything in about a minute, including a model-based test of publish and the feed
(`tests/test_feed_stateful.py`: random action sequences against a fake project and a local rclone folder).
For a long soak of that test: `PODCAST_SOAK=1 uv run pytest tests/test_feed_stateful.py`
(tune with `PODCAST_SOAK_EXAMPLES`, default 200, and `PODCAST_SOAK_STEPS`, default 40).
