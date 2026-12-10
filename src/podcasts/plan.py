"""The render plan: everything that decides the audio of a lesson, computed once and purely.

`plan(lesson)` is the only place that knows which inputs change the audio. Render executes exactly
this plan and status only inspects it, so a missed input or a false positive cannot creep in.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from .engines import engine_for
from .project import FormatError, Lesson, apply_pronunciations, parse_script, sha

DEFAULT_TEMPERATURE = 0.8
DEFAULT_SEED = 7
DEFAULT_LANGUAGE = "English"
PLAN_LEN = 12  # characters of plan_hash in the MP3 name


@dataclass(frozen=True)
class Step:
    kind: str            # "chapter" | "pause" | "speech"
    title: str = ""      # chapter
    seconds: float = 0.0  # pause
    text: str = ""       # speech, after pronunciations
    key: str = ""        # speech: chunk cache key


@dataclass
class Plan:
    steps: list[Step]
    engine_identity: str
    ref_bytes: bytes     # the voice wav, read once; synthesis uses these bytes, never the live file
    ref_text: str
    temperature: float
    seed: int
    language: str
    loudness: float
    bitrate: str
    plan_hash: str

    @property
    def plan12(self) -> str:
        return self.plan_hash[:PLAN_LEN]

    @property
    def chunks(self) -> list[Step]:
        return [s for s in self.steps if s.kind == "speech"]

    def missing_chunks(self, cache: Path) -> list[str]:
        """Distinct chunk keys not yet in the cache, in plan order."""
        seen: dict[str, None] = {}
        for s in self.chunks:
            if not (cache / f"{s.key}.wav").exists():
                seen.setdefault(s.key)
        return list(seen)


def chunk_cache_dir(root: Path) -> Path:
    return root / "cache" / "chunks"


def episodes_dir(lesson: Lesson) -> Path:
    return lesson.root / lesson.config.get("output_dir", "episodes")


# Bump when the processing applied to synthesised audio (trim, fades) changes: chunks cached under the
# old processing must not be reused.
CHUNK_PROCESSING = "2"


def chunk_key(engine_identity: str, ref_bytes: bytes, ref_text: str, text: str, temperature: float, seed: int,
              language: str) -> str:
    return sha(engine_identity, ref_bytes, ref_text, text, str(temperature), str(seed), language, CHUNK_PROCESSING)


def plan(lesson: Lesson) -> Plan:
    """Compute the plan from the lesson's files. Raises FormatError when it cannot be planned."""
    cfg = lesson.config
    tts, audio = cfg["tts"], cfg.get("audio") or {}
    if not lesson.script_path.exists():
        raise FormatError(f"{lesson.script_path.name}: no script")
    sections, problems = parse_script(lesson.script_path.read_text(), int(tts.get("max_chunk_chars", 450)))
    if problems:
        raise FormatError("script format problems: " + "; ".join(problems))
    voice = cfg.get("voice")
    wav = lesson.root / "voices" / f"{voice}.wav"
    txt = wav.with_suffix(".txt")
    try:
        ref_bytes = wav.read_bytes()
        ref_text = txt.read_text().strip()
    except OSError as e:
        raise FormatError(f"voice '{voice}' missing: need voices/{voice}.wav and voices/{voice}.txt ({e})") from e
    identity = engine_for(tts).identity()  # EngineUnavailable (a FormatError) when the model is not downloaded
    temperature = float(tts.get("temperature", DEFAULT_TEMPERATURE))
    seed = int(tts.get("seed", DEFAULT_SEED))
    language = cfg.get("language", DEFAULT_LANGUAGE)
    section_pause = float(audio.get("section_pause", 1.6))
    paragraph_pause = float(audio.get("paragraph_pause", 0.7))
    sentence_pause = float(audio.get("sentence_pause", 0.25))
    table = lesson.pronunciations()

    steps: list[Step] = []
    for si, sec in enumerate(sections):
        if si > 0:
            steps.append(Step("pause", seconds=section_pause))
        steps.append(Step("chapter", title=sec.title))
        for gi, seg in enumerate(sec.segments):
            if seg.kind == "pause":
                steps.append(Step("pause", seconds=seg.seconds))
                continue
            text = apply_pronunciations(seg.text, table)
            steps.append(Step("speech", text=text,
                              key=chunk_key(identity, ref_bytes, ref_text, text, temperature, seed, language)))
            if gi != len(sec.segments) - 1:
                steps.append(Step("pause", seconds=paragraph_pause if seg.paragraph_end else sentence_pause))
    loudness = float(audio.get("loudness", -16))
    bitrate = str(audio.get("bitrate", "128k"))
    body = [[s.kind, s.title, s.seconds, s.key] for s in steps]
    plan_hash = sha(json.dumps({"steps": body, "loudness": loudness, "bitrate": bitrate}))
    return Plan(steps, identity, ref_bytes, ref_text, temperature, seed, language, loudness, bitrate, plan_hash)


def audio_path(lesson: Lesson, p: Plan) -> Path:
    return episodes_dir(lesson) / f"{lesson.key}.{p.plan12}.mp3"


def episode_files(lesson: Lesson) -> list[Path]:
    """The lesson's MP3s in episodes/, whatever plan they were rendered for."""
    pat = re.compile(re.escape(lesson.key) + rf"\.[0-9a-f]{{{PLAN_LEN}}}\.mp3")
    d = episodes_dir(lesson)
    return sorted(f for f in d.iterdir() if pat.fullmatch(f.name)) if d.is_dir() else []


def current_audio(lesson: Lesson, p: Plan | None = None) -> Path | None:
    """The MP3 the feed uses: the one for the current plan, else the newest other one."""
    files = episode_files(lesson)
    if p is not None and audio_path(lesson, p) in files:
        return audio_path(lesson, p)
    return max(files, key=lambda f: f.stat().st_mtime_ns) if files else None
