---
name: podcast-lesson
description: Plan an audio-lesson series on a technical topic and write its lesson notes for the `podcast` pipeline (markdown notes -> spoken script -> local TTS -> MP3). Use when the user wants to learn a topic by listening, asks for a lesson, episode, series or syllabus for their podcast/audio lessons, or wants a lesson rendered.
---

# Podcast lessons

The user learns technical topics by listening to audio lessons they generate locally. This skill
plans a series, writes lesson notes in the format the `podcast` CLI expects, validates them and
starts rendering. The CLI owns the formats: never guess them, and check every file with it.

## Find the project

Look for `podcast.yaml` in the current folder or its parents. If there is none, ask where the
lessons project lives (it has `podcast.yaml`, `lessons/`, `prompts/`). Run commands from there:
`podcast …` if installed, otherwise `uv run podcast …`.

Read `podcast.yaml` (defaults: voice, audience, length) and list existing work with
`podcast status`. Existing series live in `lessons/<series>/`.

## 1. Understand the learner (keep it short)

Ask at most 2–3 questions, in one message, unless the user already said:
- What they already know that this can build on (e.g. SQL, Kafka, Python).
- What they want to be able to do afterwards (operate it, design with it, pass an interview…).
- Rough series size or time budget. Default: 6–10 lessons of 12–15 minutes.

## 2. Plan the series

Write `lessons/<series-slug>/README.md`: one paragraph on the goal and the learner, then a numbered
list of lessons, each with a title, one sentence of what it teaches and what it builds on. Order so
each lesson rests on the previous ones; one big idea per lesson. Show the plan and let the user
adjust it before writing lessons.

## 3. Write lesson notes

One file per lesson: `lessons/<series-slug>/NN-short-name.md` (NN = two-digit episode number).
Notes are the *content* — an outline or article. Do not write the spoken script here; the pipeline
turns notes into a script with `prompts/script_writer.md`.

```markdown
---
title: "Mappings and analyzers"        # required
series: Elasticsearch                  # defaults to the folder name
episode: 2
length: 15min                          # optional, overrides podcast.yaml
audience: "Backend dev, knows SQL"     # optional, overrides podcast.yaml
prompt: |                              # optional: instructions for the script writer
  Focus on why mappings matter in practice. Compare to SQL schemas.
  End by teasing episode 3.
pronounce:                             # optional: spoken forms for this lesson
  _mapping: underscore mapping
---

## Section heading
- Facts, concepts, examples, pitfalls, comparisons — as bullets or prose
- Code and API snippets are fine here; the script writer turns them into speech
```

Allowed frontmatter keys: title, series, episode, voice, format, length, audience, prompt,
pronounce, language, and overrides of the `tts`, `check`, `audio`, `script` settings. `format`
is `lecture` (the only supported value for now).

Write notes that are accurate and specific: the script writer stays faithful to them and is told
not to invent version-specific details. Put the teaching intent in `prompt:` (what to emphasize,
what to compare to, what to cut). Use `##` headings for the lesson's main parts; they guide the
chapters.

If a term will be mispronounced (API names with underscores, acronyms said as words or letters),
add it to the lesson's `pronounce:` or, if it applies across lessons, to `pronunciations.yaml`.

## 4. Validate

Run `podcast check lessons/<series-slug>` and fix every problem it reports before continuing.

## 5. Render (only when the user wants audio now)

Rendering is slow (roughly real time, on the GPU) and the CLI keeps the Mac awake by itself.
Start it in the background and tell the user where the episodes will appear:

```
podcast render lessons/<series-slug>      # writes missing scripts, renders, skips finished lessons
```

Episodes land in `episodes/<series>/NN-short-name.mp3` with chapters. Spoken scripts are written
next to the notes as `NN-short-name.script.md`; the user may edit them and re-render (only changed
paragraphs are re-rendered). `podcast script <file> --force` rewrites a script after the notes changed.

## Writing a script directly

Only if the user asks you to write the spoken script yourself: read `prompts/script_writer.md` and
follow it exactly, write `NN-short-name.script.md` with frontmatter `title` and `series`, and run
`podcast check` on it.
