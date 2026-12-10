"""One-off migration of an existing project to the redesigned layout. Not a podcast command.

    uv run python scripts/migrate_once.py [--root DIR]            # dry run: prints every verdict, writes nothing
    uv run python scripts/migrate_once.py [--root DIR] --apply    # writes

It copies and adds, it never moves or deletes: build/ and the old MP3s stay as the backup.

1. Every verdict is computed first, from the files exactly as they are (and ignoring the fields this
   script adds: `id` in notes, `id`/`inputs`/`body_sha` in scripts), so a rerun after an interruption
   reaches the same verdicts.
2. Writes then happen in an order that keeps those verdicts reproducible: ids into notes, chunks to
   cache/chunks/<new key>, MP3s to episodes/<id>.<plan12>.mp3, and last the scripts (rewriting a script
   changes the text the legacy MP3 stamp was computed from).

The legacy hash functions are copied here from the code before the redesign.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

from podcasts.engines import engine_for
from podcasts.plan import audio_path, chunk_cache_dir, chunk_key, episode_files, episodes_dir, plan
from podcasts.project import (ID_RE, FormatError, Lesson, _slug, find_lessons, find_root, sha, split_frontmatter)

# Frontmatter keys the legacy script hash covered (the code before the redesign).
LEGACY_SCRIPT_KEYS = ("title", "series", "episode", "prompt", "audience", "length", "format", "language")
STALE_PLAN12 = "0" * 12  # name part of an old MP3 whose stamp did not match: no plan hashes to it
ADDED_NOTES = ("id",)
ADDED_SCRIPT = ("id", "inputs", "body_sha")


# ---------- legacy hashes (field-tolerant) ----------

def strip_added(text: str, keys: tuple[str, ...]) -> str:
    """Remove the top-level frontmatter lines this migration adds, so legacy hashes ignore them."""
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    if end == -1:
        return text
    head = "\n".join(ln for ln in text[:end].split("\n")
                     if not re.match(rf"({'|'.join(keys)})\s*:", ln))
    return head + text[end:]


def legacy_notes_hashes(lesson: Lesson) -> set[str]:
    """The two hashes a legacy script's notes_hash can carry: whole notes file, or body + script keys."""
    whole = sha(strip_added(lesson.notes.read_text(), ADDED_NOTES))
    keys = {k: lesson.meta.get(k) for k in LEGACY_SCRIPT_KEYS}
    return {whole, sha(yaml.safe_dump(keys, sort_keys=True), lesson.body)}


def legacy_render_hash(lesson: Lesson, script_text: str) -> str:
    voice = lesson.config.get("voice")
    vwav = lesson.root / "voices" / f"{voice}.wav"
    return sha(
        script_text,
        vwav.read_bytes() if vwav.exists() else b"",
        yaml.safe_dump(lesson.config.get("tts"), sort_keys=True),
        yaml.safe_dump(lesson.config.get("audio"), sort_keys=True),
        yaml.safe_dump(lesson.pronunciations(), sort_keys=True),
        lesson.title, lesson.series,
    )


def legacy_chunk_key(model: str, ref_bytes: bytes, ref_text: str, text: str, tts: dict) -> str:
    return sha(model, ref_bytes, ref_text, text, str(tts.get("temperature")), str(tts.get("seed")))


# ---------- verdicts ----------

@dataclass
class ChunkMove:
    old: Path            # build/.../chunks/<old key>.wav
    new_key: str
    status: str          # "copy" | "present" | "skip"
    why: str = ""


@dataclass
class LessonVerdict:
    lesson: Lesson
    id: str
    write_id: bool = False
    script: str = "none"        # none | write | already | unmatched
    script_why: str = ""
    new_script: str = ""
    mp3: str = "none"           # none | copy | stale | already
    mp3_why: str = ""
    mp3_from: Path | None = None
    mp3_to: Path | None = None
    chunks: list[ChunkMove] = field(default_factory=list)


def _legacy_dirs(lesson: Lesson) -> tuple[Path, Path]:
    cfg = lesson.config
    build = lesson.root / cfg.get("build_dir", "build") / _slug(lesson.series) / lesson.slug
    mp3 = lesson.root / cfg.get("output_dir", "episodes") / _slug(lesson.series) / f"{lesson.slug}.mp3"
    return build, mp3


def verdict_for(lesson: Lesson) -> LessonVerdict:
    lid = lesson.id or lesson.suggested_id
    v = LessonVerdict(lesson, lid, write_id=lesson.id is None)
    lesson.meta["id"] = lid  # in memory only: plan() and audio_path() need it
    build, old_mp3 = _legacy_dirs(lesson)
    script = lesson.sibling_script
    script_text = script.read_text() if script.exists() else ""
    smeta = split_frontmatter(script_text)[0] if script_text else {}

    # script
    if not script_text:
        v.script = "none"
    elif "inputs" in smeta:
        v.script, v.script_why = "already", "has inputs already"
    elif smeta.get("notes_hash") is None or smeta["notes_hash"] in legacy_notes_hashes(lesson):
        v.script = "write"
        body = split_frontmatter(script_text)[1]
        front = {"id": lid, "inputs": lesson.script_inputs, "body_sha": sha(body.strip())}
        v.new_script = "---\n" + yaml.safe_dump(front, sort_keys=False) + "---\n" + body
        v.script_why = "legacy notes hash matched" if smeta.get("notes_hash") else "no notes hash"
    else:
        v.script = "unmatched"
        v.script_why = "legacy notes hash differs from the notes: left unchanged (script was outdated)"

    # plan, MP3 and chunks
    try:
        p = plan(lesson) if script_text else None
    except FormatError as e:
        p, why = None, str(e)
    else:
        why = "no script"
    v.mp3_to = audio_path(lesson, p) if p else None
    stale_to = episodes_dir(lesson) / f"{lid}.{STALE_PLAN12}.mp3"
    stamp = build / "rendered.hash"
    if not old_mp3.exists():
        v.mp3, v.mp3_why = "none", "no old MP3"
    elif episode_files(lesson):
        v.mp3, v.mp3_why = "already", "already copied"
    elif (p is not None and v.script != "already" and stamp.exists()
          and stamp.read_text().strip() == legacy_render_hash(lesson, strip_added(script_text, ADDED_SCRIPT))):
        v.mp3, v.mp3_from, v.mp3_why = "copy", old_mp3, "old stamp matched"
    else:
        # the new layout only sees episodes/<id>.<plan12>.mp3, so a copy under a plan12 no plan has is
        # what makes the lesson show audio-outdated (and keeps the audio) instead of needs-audio
        v.mp3, v.mp3_from, v.mp3_to = "stale", old_mp3, stale_to
        v.mp3_why = ("cannot plan: " + why) if p is None else "old stamp differs or cannot be rechecked"

    v.chunks = chunk_moves(lesson, build / "chunks")
    return v


def chunk_moves(lesson: Lesson, old_dir: Path) -> list[ChunkMove]:
    out: list[ChunkMove] = []
    if not old_dir.is_dir():
        return out
    cfg = lesson.config
    tts = cfg["tts"]
    voice = cfg.get("voice")
    wav = lesson.root / "voices" / f"{voice}.wav"
    try:
        ref_bytes, ref_text = wav.read_bytes(), wav.with_suffix(".txt").read_text().strip()
    except OSError:
        ref_bytes = ref_text = None
    cache = chunk_cache_dir(lesson.root)
    identity = engine_for(tts).identity()  # the plan's key input: copied chunks must land where plan() looks
    for f in sorted(old_dir.glob("*.wav")):
        if ".try" in f.name:
            continue
        info = f.with_suffix(".json")
        if ref_bytes is None:
            out.append(ChunkMove(f, "", "skip", "voice missing"))
            continue
        try:
            text = json.loads(info.read_text())["text"]
        except (OSError, ValueError, KeyError):
            out.append(ChunkMove(f, "", "skip", "no readable .json with its text"))
            continue
        if legacy_chunk_key(tts["model"], ref_bytes, ref_text, text, tts) != f.stem:
            out.append(ChunkMove(f, "", "skip", "made with other settings than the current ones"))
            continue
        key = chunk_key(identity, ref_bytes, ref_text, text, float(tts.get("temperature", 0.8)),
                        int(tts.get("seed", 7)), cfg.get("language", "English"))
        out.append(ChunkMove(f, key, "present" if (cache / f"{key}.wav").exists() else "copy"))
    return out


def compute(root: Path) -> tuple[list[LessonVerdict], list[str]]:
    """All verdicts, reading only. Returns (verdicts, problems); problems block --apply."""
    lessons, problems = [], []
    for path in find_lessons([root / "lessons"]):
        try:
            lessons.append(Lesson.load(path))
        except FormatError as e:
            problems.append(f"{path}: {e}")
    verdicts = []
    for les in lessons:
        lid = les.id or les.suggested_id
        if not ID_RE.match(lid):
            problems.append(f"{les.notes}: id '{lid}' is not valid (lowercase letters, digits, hyphens)")
            continue
        verdicts.append(verdict_for(les))
    seen: dict[str, Path] = {}
    for v in verdicts:
        if v.id in seen:
            problems.append(f"id '{v.id}' would be used by both {seen[v.id]} and {v.lesson.notes}")
        seen.setdefault(v.id, v.lesson.notes)
    return verdicts, problems


# ---------- writes (copy and add only) ----------

def _copy_atomic(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".tmp")
    shutil.copyfile(src, tmp)
    tmp.replace(dst)


def write_ids(verdicts: list[LessonVerdict]) -> None:
    for v in verdicts:
        if not v.write_id:
            continue
        path = v.lesson.notes
        text = path.read_text()
        if text.startswith("---\n"):
            new = f"---\nid: {v.id}\n" + text[4:]
        else:
            new = f"---\nid: {v.id}\n---\n" + text
        path.write_text(new)


def copy_chunks(verdicts: list[LessonVerdict]) -> None:
    for v in verdicts:
        cache = chunk_cache_dir(v.lesson.root)
        for c in v.chunks:
            if c.status == "skip" or (cache / f"{c.new_key}.wav").exists():
                continue
            _copy_atomic(c.old.with_suffix(".json"), cache / f"{c.new_key}.json")
            _copy_atomic(c.old, cache / f"{c.new_key}.wav")  # the wav appears last, as in render


def copy_mp3s(verdicts: list[LessonVerdict]) -> None:
    for v in verdicts:
        if v.mp3 in ("copy", "stale"):
            assert v.mp3_from and v.mp3_to
            _copy_atomic(v.mp3_from, v.mp3_to)


def write_scripts(verdicts: list[LessonVerdict]) -> None:
    for v in verdicts:
        if v.script == "write":
            v.lesson.sibling_script.write_text(v.new_script)


def apply(verdicts: list[LessonVerdict]) -> None:
    write_ids(verdicts)
    copy_chunks(verdicts)
    copy_mp3s(verdicts)
    write_scripts(verdicts)  # last: it changes the script text the legacy MP3 stamp was computed from


# ---------- report ----------

def report(root: Path, verdicts: list[LessonVerdict], problems: list[str], out=print) -> None:
    rel = lambda p: p.relative_to(root)  # noqa: E731
    for v in verdicts:
        out(f"{rel(v.lesson.notes)}")
        out(f"  id:      {v.id} ({'write into notes' if v.write_id else 'already in notes'})")
        if v.script == "write":
            out(f"  script:  write {{id, inputs, body_sha}} to {rel(v.lesson.sibling_script)} ({v.script_why})")
        elif v.script != "none":
            out(f"  script:  {v.script}: {v.script_why}")
        else:
            out("  script:  none")
        if v.mp3 in ("copy", "stale"):
            out(f"  mp3:     {v.mp3} {rel(v.mp3_from)} -> {rel(v.mp3_to)} ({v.mp3_why}"
                + (")" if v.mp3 == "copy" else "); lesson shows audio-outdated)"))
        else:
            out(f"  mp3:     {v.mp3}: {v.mp3_why}")
        n = {s: sum(c.status == s for c in v.chunks) for s in ("copy", "present", "skip")}
        out(f"  chunks:  {n['copy']} to copy, {n['present']} already in the cache, {n['skip']} skipped")
        for c in v.chunks:
            if c.status == "skip":
                out(f"    skip {rel(c.old)}: {c.why}")
            else:
                out(f"    {c.status} {c.old.stem[:8]} -> cache/chunks/{c.new_key[:8]}")
    for p in problems:
        out(f"PROBLEM: {p}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path, default=Path.cwd(), help="project directory (default: here)")
    ap.add_argument("--apply", action="store_true", help="write; without it nothing is changed")
    args = ap.parse_args(argv)
    root = find_root(args.root)
    verdicts, problems = compute(root)
    report(root, verdicts, problems)
    if problems:
        print("nothing written: fix the problems above first")
        return 1
    if not args.apply:
        print("dry run: nothing written. Rerun with --apply to write.")
        return 0
    apply(verdicts)
    print("applied. build/ and the old MP3s are untouched; delete them when you are satisfied.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
