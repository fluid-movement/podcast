# Audio lessons

Turn markdown lesson notes into podcast episodes, with text-to-speech running locally on Apple Silicon.

```
lessons/<series>/NN-name.md          your notes (outline or article) + frontmatter
        │  podcast script            Claude (claude -p) writes a script for listening
        ▼
lessons/<series>/NN-name.script.md   spoken script: ## chapters, paragraphs, [pause 4s]
        │  podcast render            Qwen3-TTS clones voices/<voice>.wav per paragraph,
        ▼                            Whisper re-checks each chunk, ffmpeg assembles
episodes/<series>/NN-name.mp3        -16 LUFS, ID3 tags, one chapter per section
```

## Setup

Needs macOS on Apple Silicon, [uv](https://docs.astral.sh/uv/), ffmpeg, [just](https://just.systems),
the `claude` CLI (writes the scripts) and optionally `awake` (keeps the Mac awake while rendering).

```
just setup        # Python deps, `podcast` on your PATH, the podcast-lesson agent skill
```

Models (several GB) download from Hugging Face on first use.

## Use

```
podcast status                          # every lesson and what it needs
podcast check lessons/elasticsearch     # validate frontmatter, scripts, voices
podcast render lessons/elasticsearch    # write missing scripts, render, skip what's done
podcast script <file> --force           # rewrite a script after changing the notes
podcast voice add <name> <clip.wav>     # save a reference voice (cut at a sentence end)
just tui                                # terminal UI over all of the above
```

Or ask Claude Code to plan a series: the `podcast-lesson` skill asks what you know, writes a series
plan and lesson notes, validates them and starts the render.

Rendering is cached per paragraph: edit a sentence in a script and only that paragraph is re-rendered.

## Lesson notes

```markdown
---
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

## Layout

| Path | What |
|---|---|
| `podcast.yaml` | project defaults |
| `pronunciations.yaml` | spoken replacements applied before TTS |
| `prompts/script_writer.md` | how scripts are written (shared by the CLI and the skill) |
| `voices/` | reference voices: `<name>.wav` + exact transcript `<name>.txt` |
| `lessons/` | notes and scripts (versioned) |
| `episodes/`, `build/` | generated audio and chunk cache (not versioned) |
| `skills/podcast-lesson/` | Claude Code skill |
| `tui/` | Go terminal UI |
| `scripts/` | model comparison: renders a sample with every candidate model into `out/` |
