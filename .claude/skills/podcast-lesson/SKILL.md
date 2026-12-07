---
name: podcast-lesson
description: Plan an audio-lesson series on a technical topic and write lesson notes that are easy to follow by ear, for this repo's `podcast` pipeline (markdown notes -> spoken script -> local TTS -> MP3). Use when the user wants to learn a topic by listening, asks for a lesson, episode, series or syllabus, wants a lesson or script to explain something better, or wants a lesson rendered.
---

# Podcast lessons

The user learns technical topics by listening — walking, commuting, doing the dishes. They hear each
lesson once, at the voice's pace, and cannot see code, scroll back or look anything up. Everything
below serves one goal: a listener who knows what the audience line says can follow every minute.

How a lesson gets its words: `podcast script` (or `render`) runs Claude with `prompts/script_writer.md`
as the system prompt. That prompt owns *how to speak* (short sentences, signposting, recall questions,
no visuals). The script writer sees only the lesson's **notes body, `prompt:`, audience and length**
— not the title, the episode number, the series plan or other lessons — and stays faithful to the
notes. So *what is explained, in what order, with which examples* is decided here, in the notes.
If something is not in the notes or `prompt:`, the listener will not hear it.

The `podcast` CLI owns the file formats; check every file with it instead of reasoning about formats.
Run commands from the repo root: `podcast …`, or `uv run podcast …` if it is not installed. Start
with `podcast status` and read `podcast.yaml` for the default audience and length.

## 1. Understand the learner

Ask at most 2–3 questions, in one message, unless the user already said:
- What they already know that this can build on (e.g. SQL, Kafka, Python).
- What they want to do afterwards (operate it, design with it, pass an interview…), and a real case
  from their work: it becomes the running example.
- Rough series size or time budget. Default: 6–10 lessons of 12–15 minutes.

Turn the first answer into the audience line (`audience:` in frontmatter, or the default in
`podcast.yaml`): concrete knowledge, not a job title — "backend engineer who knows SQL indexes and
REST APIs, never used a search engine".

## 2. Plan the series

Write `lessons/<series-slug>/README.md`: one paragraph on the goal and the learner, the running
example, then a numbered list of lessons. For each lesson:

- **Title** and **the one idea**, as a sentence the listener could repeat afterwards.
- **Builds on**: earlier lessons and outside knowledge it relies on.
- **Introduces**: the new terms, at most 3–4. More means the lesson holds two ideas: split it.

Order the series so that:
- Every term is introduced before any lesson uses it (check the Introduces/Builds on lists).
- The mental model comes first, mechanics next, tuning, operations and edge cases last. Lesson 1
  follows one concrete thing through the whole system, end to end, before any part is named in detail.
- One running example from the user's world is carried through the series; new examples only when it
  cannot show the idea.
- A 15-minute lesson is about 2,000 spoken words: room for 3–4 sections, one worked example and a
  recap. If the outline does not fit, cut or split — never compress.

Show the plan and let the user adjust it before writing lessons.

## 3. Write lesson notes

One file per lesson: `lessons/<series-slug>/NN-short-name.md` (NN = two-digit episode number).
Notes are the *content* — an outline or article, not the spoken script.

```markdown
---
id: elasticsearch-02-mappings          # required: unique readable slug, never changes
title: "Mappings and analyzers"        # required
series: Elasticsearch                  # defaults to the folder name
episode: 2
length: 15min                          # optional, overrides podcast.yaml
audience: "Backend dev, knows SQL"     # optional, overrides podcast.yaml
prompt: |                              # optional: instructions for the script writer
  Episode 2 of 8. Previously: an index is a set of JSON documents; search works through an
  inverted index, a map from each word to the documents that contain it.
  Focus on why mappings matter in practice; compare to SQL schemas. Skip dynamic templates.
  End by saying episode 3 covers relevance scoring.
pronounce:                             # optional: spoken forms for this lesson
  _mapping: underscore mapping
---

## Why the same text can be searched differently
- Facts, mechanisms, the worked example, pitfalls, comparisons — as bullets or prose
- Code and API snippets are fine; the script writer turns them into speech
```

Always write `id:` when you create notes: `<series-slug>-NN-short-name` (lowercase letters, digits,
hyphens), unique across the project. It is the lesson's identity (feed GUID, MP3 name, script pairing)
and must never change, even if the file or title is renamed. Other keys (voice, language, description,
`tts`/`check`/`audio`/`script` overrides) exist; `podcast check` reports unknown or malformed ones.

### Continuity goes in `prompt:`

The script writer knows nothing about the series. In `prompt:` say which episode this is, restate in
one sentence each the earlier terms this lesson relies on (with their plain definitions), and what the
next episode covers. Also put the teaching intent there: what to emphasize, what to compare to, what
to leave out.

### Make each section teachable

Use `##` headings for the 3–4 main parts; they guide the chapters. Each section should give the
script writer:

1. **The problem first.** The question or failure this idea answers, before the mechanism. Why
   before how.
2. **Plain definitions.** Each new term once, in everyday words, tied to something the audience
   already knows ("like a book's index, but for every word"). Where the comparison stops holding,
   say so. Use one name per concept throughout; no synonyms.
3. **A worked example with real values.** A specific document, query, request or number, from the
   running example where possible, followed step by step: "first…, then…, so…". Mechanisms are
   sequences the listener can replay in their head.
4. **The misconception.** What people commonly get wrong here, and why it is wrong.
5. **The takeaway.** One sentence the section should leave behind.

And for the ear:
- Lists of more than three items do not survive listening: group them, or keep the three that matter.
- Code: note what it does and its shape. Keep exact names only when the listener will need to
  recognize them later (an endpoint, a setting they will type).
- Numbers: few, rounded, with a sense of scale ("about a thousand times faster than…").
- Cut anything the lesson's one idea does not need; it goes to a later lesson or nowhere.

### Accuracy

Be specific and correct: the script writer is told not to invent version-specific details, so
missing facts become vague speech. Name the version when behaviour depends on it. If you are not sure
of a detail, leave it out or check it; do not hedge in the notes.

### Pronunciation

If a term will be mispronounced (names with underscores or dots, acronyms said as letters or as a
word), add it to the lesson's `pronounce:`, or to `pronunciations.yaml` if it applies across lessons.

## 4. Check

Run `podcast check lessons/<series-slug>` and fix everything it reports. Then read each lesson's notes
as the listener, and fix them until the answer to each is yes:
- Can the lesson's one idea be said in one sentence, and does every section serve it?
- Is every term defined before it is used, in these notes or in `prompt:`?
- Does every section have a concrete example, not just a description?
- Does it fit the length at about 150 words a minute without rushing?

## 5. Scripts and rendering (only when the user wants audio now)

Rendering is slow (roughly real time, on the GPU) and the CLI keeps the Mac awake by itself.
Start it in the background and tell the user where the episodes will appear:

```
podcast render lessons/<series-slug>      # writes missing scripts, renders, skips finished lessons
```

Spoken scripts are written next to the notes as `NN-short-name.script.md`; episodes land in
`episodes/` with chapters. `podcast script <file>` writes a script without rendering it, and rewrites
scripts whose notes or `prompt:` changed; a script edited by hand refuses without `--force`.

If the user asks you to review a script, read it as heard once, against the checklist in step 4:
undefined terms, missing examples, long lists, references to visuals, sections that drift from the
one idea. Fix the cause in the notes or `prompt:` and regenerate; edit the script by hand only for
small wording fixes (re-rendering then redoes only the changed paragraphs).

## Writing a script directly

Only if the user asks you to write the spoken script yourself: read `prompts/script_writer.md` and
follow it exactly, write `NN-short-name.script.md` with frontmatter `id:` (the notes' id), and run
`podcast check` on it.
