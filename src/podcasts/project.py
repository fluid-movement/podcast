"""Project discovery, config merging and the lesson/script file formats."""

from __future__ import annotations

import copy
import hashlib
import io
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

import yaml

CONFIG_NAME = "podcast.yaml"
SCRIPT_SUFFIX = ".script.md"
PAUSE_RE = re.compile(r"^\[pause\s+(\d+(?:\.\d+)?)s\]$")

# Frontmatter keys a lesson may set. Anything else is reported by `podcast check`.
LESSON_KEYS = {
    "id", "title", "series", "episode", "voice", "format", "length", "audience", "prompt",
    "pronounce", "language", "tts", "check", "audio", "script", "description",
}
ID_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
DEFAULT_AUDIENCE = "software engineer"
DEFAULT_LENGTH = "15min"
FORMATS = {"lecture"}  # "dialogue" later


class FormatError(Exception):
    pass


def find_root(start: Path) -> Path:
    start = start.resolve()
    for d in [start, *start.parents] if start.is_dir() else [start.parent, *start.parent.parents]:
        if (d / CONFIG_NAME).exists():
            return d
    raise FormatError(f"no {CONFIG_NAME} found above {start}")


SECTIONS = ("tts", "check", "audio", "script", "publish")


@dataclass
class ProjectConfig:
    """podcast.yaml, loaded and validated once. `data` is the raw mapping."""
    root: Path
    data: dict

    @property
    def tts(self) -> dict:
        return self.data["tts"]


def load_config(root: Path) -> ProjectConfig:
    """Read and validate podcast.yaml. Every problem is a FormatError naming the key."""
    path = root / CONFIG_NAME
    try:
        data = yaml.safe_load(path.read_text())
    except yaml.YAMLError as e:
        raise FormatError(f"{CONFIG_NAME} is not valid YAML: {e}") from e
    except OSError as e:
        raise FormatError(f"cannot read {path}: {e}") from e
    if data is None:
        data = {}
    if not isinstance(data, dict):
        raise FormatError(f"{CONFIG_NAME} must be a YAML mapping, got {type(data).__name__}")
    if "tts" not in data:
        raise FormatError(f"{CONFIG_NAME}: 'tts' is missing (needs a tts: block with at least model:)")
    for key in SECTIONS:
        if key in data and not isinstance(data[key], dict):
            raise FormatError(f"{CONFIG_NAME}: '{key}' must be a mapping, got {data[key]!r}")
    if not isinstance(data["tts"].get("model"), str):
        raise FormatError(f"{CONFIG_NAME}: 'tts.model' must be set to a model name")
    return ProjectConfig(root, data)


def deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = deep_merge(out[k], v)
        else:
            out[k] = v
    return out


def split_frontmatter(text: str) -> tuple[dict, str, int]:
    """Return (frontmatter, body, line number where body starts)."""
    if not text.startswith("---\n"):
        return {}, text, 1
    end = text.find("\n---", 4)
    if end == -1:
        raise FormatError("frontmatter starts with --- but is never closed")
    raw = text[4:end]
    try:
        meta = yaml.safe_load(raw) or {}
    except yaml.YAMLError as e:
        raise FormatError(f"frontmatter is not valid YAML: {e}") from e
    if not isinstance(meta, dict):
        raise FormatError("frontmatter must be a YAML mapping")
    rest = text[end + 4:]
    nl = rest.find("\n")
    body = rest[nl + 1:] if nl != -1 else ""
    return meta, body, raw.count("\n") + 4


def sha(*parts: str | bytes) -> str:
    h = hashlib.sha256()
    for p in parts:
        h.update(p if isinstance(p, bytes) else p.encode())
        h.update(b"\0")
    return h.hexdigest()[:16]


@dataclass
class Lesson:
    notes: Path            # lessons/<series>/NN-name.md
    root: Path
    meta: dict             # frontmatter of the notes
    body: str
    config: dict = field(default_factory=dict)  # podcast.yaml merged with frontmatter

    @classmethod
    def load(cls, path: Path) -> "Lesson":
        path = path.resolve()
        if path.name.endswith(SCRIPT_SUFFIX):
            path = path.with_name(path.name[: -len(SCRIPT_SUFFIX)] + ".md")
        root = find_root(path)
        meta, body, _ = split_frontmatter(path.read_text())
        base = load_config(root).data
        lesson_over = {k: v for k, v in meta.items() if k in ("voice", "language", "tts", "check", "audio")}
        for k in ("tts", "check", "audio"):
            if k in lesson_over and not isinstance(lesson_over[k], dict):
                raise FormatError(f"{path.name}: frontmatter '{k}' must be a mapping, got {lesson_over[k]!r}")
        script_over = {k: meta[k] for k in ("audience", "length") if k in meta}
        config = deep_merge(base, lesson_over)
        config["script"] = deep_merge(config.get("script", {}), script_over)
        return cls(notes=path, root=root, meta=meta, body=body, config=config)

    @property
    def sibling_script(self) -> Path:
        return self.notes.with_name(self.notes.stem + SCRIPT_SUFFIX)

    @property
    def script_path(self) -> Path:
        """The script that carries this lesson's id (anywhere under lessons/), else the file next to the notes."""
        sib = self.sibling_script
        lid = self.id
        if lid is None:
            return sib
        if sib.exists() and script_meta(sib).get("id") == lid:
            return sib
        lessons = self.root / "lessons"
        if lessons.is_dir():
            for f in sorted(lessons.rglob("*" + SCRIPT_SUFFIX)):
                if f != sib and script_meta(f).get("id") == lid:
                    return f
        return sib

    @property
    def slug(self) -> str:
        return self.notes.stem

    @property
    def series(self) -> str:
        return self.meta.get("series") or self.notes.parent.name

    @property
    def title(self) -> str:
        return self.meta.get("title") or self.slug

    @property
    def id(self) -> str | None:
        v = self.meta.get("id")
        return v.strip() if isinstance(v, str) and v.strip() else None

    @property
    def suggested_id(self) -> str:
        return f"{_slug(self.series)}-{_slug(self.slug)}"

    @property
    def id_hint(self) -> str:
        return f"{self.notes.name}: has no id; add this line to its frontmatter: id: {self.suggested_id}"

    @property
    def script_inputs(self) -> str:
        """What Claude is given: notes body, the lesson's prompt, audience and length. Title, series and
        episode number are not inputs, so renaming or renumbering never makes a script outdated."""
        s = self.config.get("script") or {}
        return sha(self.body.strip(), str(self.meta.get("prompt") or "").strip(),
                   str(s.get("audience", DEFAULT_AUDIENCE)), str(s.get("length", DEFAULT_LENGTH)))

    @property
    def script_writer(self) -> str:
        """Stamp of the script prompt file and model; a change only produces a project notice."""
        pf = self.root / "prompts" / "script_writer.md"
        data = pf.read_bytes() if pf.is_file() else b""
        return sha(data, str((self.config.get("script") or {}).get("model") or ""))

    @property
    def key(self) -> str:
        """The lesson's id: feed GUID and MP3 name (episodes/<id>.<plan12>.mp3)."""
        lid = self.id
        if lid is None:
            raise FormatError(self.id_hint)
        return lid

    def pronunciations(self) -> dict[str, str]:
        table: dict[str, str] = {}
        p = self.config.get("pronunciations")
        if p and (self.root / p).exists():
            table.update(yaml.safe_load((self.root / p).read_text()) or {})
        table.update(self.meta.get("pronounce") or {})
        return {str(k): str(v) for k, v in table.items()}


def script_meta(path: Path) -> dict:
    """A script's frontmatter; {} when it cannot be read."""
    try:
        return split_frontmatter(path.read_text())[0]
    except (FormatError, OSError):
        return {}


def script_body_sha(text: str) -> str:
    return sha(split_frontmatter(text)[1].strip())


def _slug(s: str) -> str:
    s = "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-") or "misc"


# ---------- script format ----------

@dataclass
class Segment:
    kind: str              # "speech" | "pause"
    text: str = ""
    seconds: float = 0.0
    paragraph_end: bool = True


@dataclass
class Section:
    title: str
    segments: list[Segment]


def parse_script(text: str, max_chars: int = 450, strict: bool = True) -> tuple[list[Section], list[str]]:
    """Parse a .script.md body into sections. Returns (sections, problems)."""
    meta, body, offset = split_frontmatter(text)
    problems: list[str] = []
    sections: list[Section] = []
    current = Section("Introduction", [])
    para: list[str] = []

    def flush():
        nonlocal para
        if para:
            current.segments.extend(_split_paragraph(" ".join(para), max_chars))
            para = []

    for i, line in enumerate(body.splitlines(), start=offset):
        s = line.strip()
        if not s:
            flush()
            continue
        if s.startswith("## "):
            flush()
            if current.segments:
                sections.append(current)
            current = Section(s[3:].strip(), [])
            continue
        if s.startswith("# "):  # a title line is allowed and ignored
            flush()
            continue
        m = PAUSE_RE.match(s)
        if m:
            flush()
            secs = float(m.group(1))
            if not 0 < secs <= 10:
                problems.append(f"line {i}: pause must be between 0 and 10 seconds")
            current.segments.append(Segment("pause", seconds=secs))
            continue
        if s.startswith("[pause"):
            problems.append(f"line {i}: malformed pause, use e.g. [pause 4s]")
            continue
        for pat, what in [
            (r"^([-*+]|\d+[.)])\s", "list item"), (r"^```", "code fence"), (r"^\|", "table row"),
            (r"^#{3,}\s", "sub-heading (only ## sections are allowed)"), (r"`", "inline code"),
            (r"\*\*|__", "bold"), (r"\[[^\]]+\]\([^)]+\)", "link"), (r"^>", "blockquote"),
        ]:
            if re.search(pat, s):
                problems.append(f"line {i}: {what} — scripts must be plain spoken sentences")
                break
        para.append(s)
    flush()
    if current.segments:
        sections.append(current)
    if not any(seg.kind == "speech" for sec in sections for seg in sec.segments):
        problems.append("script has no spoken text")
    return sections, problems


def _split_paragraph(text: str, max_chars: int) -> list[Segment]:
    if len(text) <= max_chars:
        return [Segment("speech", text)]
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", text)
    chunks: list[str] = []
    cur = ""
    for s in sentences:
        if cur and len(cur) + 1 + len(s) > max_chars:
            chunks.append(cur)
            cur = s
        else:
            cur = f"{cur} {s}".strip()
    if cur:
        chunks.append(cur)
    segs = [Segment("speech", c, paragraph_end=False) for c in chunks]
    segs[-1].paragraph_end = True
    return segs


def apply_pronunciations(text: str, table: dict[str, str]) -> str:
    for word in sorted(table, key=len, reverse=True):
        text = re.sub(rf"(?<![\w]){re.escape(word)}(?![\w])", table[word], text)
    return text


# ---------- validation & status ----------

# (key path, type, min, max) for numeric settings; min/max are inclusive, None = unbounded.
NUMERIC_SETTINGS = [
    ("tts.temperature", float, 0.01, 2.0),
    ("tts.seed", int, 0, None),
    ("tts.max_chunk_chars", int, 80, 2000),
    ("tts.max_batch", int, 1, 64),
    ("check.max_wer", float, 0.0, 1.0),
    ("check.retries", int, 0, 10),
    ("audio.sentence_pause", float, 0.0, 5.0),
    ("audio.paragraph_pause", float, 0.0, 10.0),
    ("audio.section_pause", float, 0.0, 10.0),
    ("audio.loudness", float, -40.0, -5.0),
]


def check_settings(config: dict, root: Path | None = None) -> list[str]:
    """Type and range problems in the effective settings."""
    from .pubsettings import check_publish

    problems = check_publish(config, root)
    for path, typ, lo, hi in NUMERIC_SETTINGS:
        node = config
        for part in path.split("."):
            node = node.get(part) if isinstance(node, dict) else None
        if node is None:
            continue
        ok_type = isinstance(node, (int, float)) and not isinstance(node, bool)
        if typ is int:
            ok_type = ok_type and float(node).is_integer()
        if not ok_type:
            problems.append(f"{path} must be {'a whole number' if typ is int else 'a number'}, got {node!r}")
            continue
        if (lo is not None and node < lo) or (hi is not None and node > hi):
            rng = f"between {lo} and {hi}" if hi is not None else f"at least {lo}"
            problems.append(f"{path} must be {rng}, got {node}")
    for key in ("voice", "language"):
        if key in config and not isinstance(config[key], str):
            problems.append(f"{key} must be a text value, got {config[key]!r}")
    return problems


def check_lesson(lesson: Lesson) -> list[str]:
    from .pubsettings import publish_env_problems

    problems = [f"{lesson.notes.name}: {p}" for p in check_settings(lesson.config, lesson.root)]
    problems += [f"{lesson.notes.name}: {p}" for p in publish_env_problems(lesson.config, lesson.root)]
    if lesson.id is None:
        problems.append(lesson.id_hint if "id" not in lesson.meta else
                        f"{lesson.notes.name}: id must be non-empty text, e.g. id: {lesson.suggested_id}")
    elif not ID_RE.match(lesson.id):
        problems.append(f"{lesson.notes.name}: id '{lesson.id}' must be lowercase letters, digits and single "
                        f"hyphens, e.g. id: {lesson.suggested_id}")
    unknown = set(lesson.meta) - LESSON_KEYS
    if unknown:
        problems.append(f"{lesson.notes.name}: unknown frontmatter keys: {', '.join(sorted(unknown))}")
    if not lesson.meta.get("title"):
        problems.append(f"{lesson.notes.name}: frontmatter needs a title")
    fmt = lesson.meta.get("format", "lecture")
    if fmt not in FORMATS:
        problems.append(f"{lesson.notes.name}: format '{fmt}' not supported (use: {', '.join(sorted(FORMATS))})")
    if "episode" in lesson.meta:
        ep = lesson.meta["episode"]
        if isinstance(ep, bool) or not isinstance(ep, int) or ep < 1:
            problems.append(f"{lesson.notes.name}: episode must be a whole number of 1 or more, got {ep!r}")
    if "description" in lesson.meta and not (isinstance(lesson.meta["description"], str)
                                             and lesson.meta["description"].strip()):
        problems.append(f"{lesson.notes.name}: description must be non-empty text")
    if "pronounce" in lesson.meta and not isinstance(lesson.meta["pronounce"], dict):
        problems.append(f"{lesson.notes.name}: pronounce must be a mapping of word: spoken form")
    if not lesson.body.strip():
        problems.append(f"{lesson.notes.name}: notes are empty")
    voice = lesson.config.get("voice")
    vdir = lesson.root / "voices"
    if not (vdir / f"{voice}.wav").exists() or not (vdir / f"{voice}.txt").exists():
        problems.append(f"voice '{voice}' missing: need voices/{voice}.wav and voices/{voice}.txt "
                        f"(create with `podcast voice add`)")
    from .engines import EngineUnavailable, engine_for

    try:
        engine_for(lesson.config["tts"]).identity()
    except EngineUnavailable as e:
        problems.append(f"tts engine: {e}")
    if lesson.script_path.exists():
        _, sp = parse_script(lesson.script_path.read_text(), lesson.config["tts"].get("max_chunk_chars", 450))
        problems += [f"{lesson.script_path.name}: {p}" for p in sp]
    return problems


def duplicate_ids(lessons: list[Lesson]) -> dict[Path, list[str]]:
    """Lessons sharing an id, by notes path -> messages naming both notes files."""
    groups: dict[str, list[Lesson]] = {}
    for les in lessons:
        if les.id is not None:
            groups.setdefault(les.id, []).append(les)
    out: dict[Path, list[str]] = {}
    for lid, group in groups.items():
        if len(group) < 2:
            continue
        for les in group:
            others = ", ".join(str(o.notes.relative_to(o.root)) for o in group if o is not les)
            out.setdefault(les.notes, []).append(
                f"{les.notes.name}: id '{lid}' is also used by {others}; every lesson needs its own id")
    return out


def duplicate_id_error(lessons: list[Lesson]) -> str | None:
    found = duplicate_ids(lessons)
    if not found:
        return None
    return "duplicate lesson ids:\n  " + "\n  ".join(m for msgs in found.values() for m in msgs)


def id_error(lessons: list[Lesson], project: list[Lesson] | None = None) -> str | None:
    """Refusal text for lessons without an id (with the exact line to paste) or with a duplicate one."""
    missing = [f"{les.notes.relative_to(les.root)}: has no id; add this line to its frontmatter: "
               f"id: {les.suggested_id}" for les in lessons if les.id is None]
    if missing:
        return "lessons need an id:\n  " + "\n  ".join(missing)
    return duplicate_id_error(project or lessons)


def episode_warnings(lessons: list[Lesson]) -> list[str]:
    """Duplicate episode numbers within a series (valid numbers only)."""
    seen: dict[tuple[str, int], list[Lesson]] = {}
    for les in lessons:
        ep = les.meta.get("episode")
        if isinstance(ep, int) and not isinstance(ep, bool) and ep >= 1:
            seen.setdefault((_slug(les.series), ep), []).append(les)
    return [f"series '{g[0].series}' has episode {ep} more than once: "
            + ", ".join(str(x.notes.relative_to(x.root)) for x in g)
            for (_, ep), g in seen.items() if len(g) > 1]


def script_state(lesson: Lesson) -> tuple[bool, bool]:
    """(stale, hand_edited) for the lesson's script. Reads only.

    Stale iff the inputs it was written from differ from the current ones. Hand-edited iff its body
    differs from the body_sha recorded when it was written."""
    smeta = script_meta(lesson.script_path)
    stale = smeta.get("inputs") not in (None, lesson.script_inputs)
    sha_ = smeta.get("body_sha")
    return stale, sha_ is not None and sha_ != script_body_sha(lesson.script_path.read_text())


def writer_notice(lessons: list[Lesson]) -> str | None:
    """One project notice when scripts were written with another prompt file or model than the current."""
    n = sum(1 for les in lessons if les.script_path.exists()
            and script_meta(les.script_path).get("writer") not in (None, les.script_writer))
    if not n:
        return None
    return f"{n} script{'s' if n > 1 else ''} written with an older prompt or model"


def model_warning(config: dict) -> str | None:
    if not (config.get("script") or {}).get("model"):
        return "script.model is not set in podcast.yaml; pin the model that writes scripts (e.g. opus)"
    return None


def lesson_status(lesson: Lesson) -> dict:
    """State of a lesson. Audio is done iff the MP3 for the current render plan exists. Writes nothing."""
    from .plan import audio_path, chunk_cache_dir, current_audio, episode_files, plan

    script_exists = lesson.script_path.exists()
    script_stale = hand_edited = False
    if script_exists:
        script_stale, hand_edited = script_state(lesson)
    has_id = lesson.id is not None
    p = None
    if script_exists:
        try:
            p = plan(lesson)
        except FormatError:
            p = None  # unplannable (bad script, missing voice): `problems` says why
    audio = current_audio(lesson, p) if has_id else None
    current = has_id and p is not None and audio_path(lesson, p).exists()
    if not script_exists:
        state = "needs-script"
    elif script_stale:
        state = "script-outdated"
    elif current:
        state = "done"
    elif has_id and episode_files(lesson):
        state = "audio-outdated"
    else:
        state = "needs-audio"
    todo = None
    if p is not None and not current:
        todo = len(p.missing_chunks(chunk_cache_dir(lesson.root)))
    problems = check_lesson(lesson)
    return {
        "id": lesson.id,
        "notes": str(lesson.notes.relative_to(lesson.root)),
        "script": str(lesson.script_path.relative_to(lesson.root)) if script_exists else None,
        "audio": str(audio.relative_to(lesson.root)) if audio else None,
        "title": lesson.title,
        "series": lesson.series,
        "state": state,
        "hand_edited": hand_edited,
        "chunks_to_synthesize": todo,
        "reencode_only": todo == 0 if todo is not None else None,
        "problems": problems,
    }


def find_lessons(paths: list[Path]) -> list[Path]:
    out: list[Path] = []
    for p in paths:
        p = p.resolve()
        if p.is_dir():
            root = find_root(p)
            skip = {root / "voices", root / "prompts", root / "skills", root / "build", root / "episodes",
                    root / "out", root / "samples", root / "scripts", root / ".venv"}
            for f in sorted(p.rglob("*.md")):
                if f.name.endswith(SCRIPT_SUFFIX) or f.name.lower() in ("readme.md", "claude.md"):
                    continue
                if any(f.is_relative_to(s) for s in skip):
                    continue
                out.append(f)
        else:
            out.append(p)
    return out


# ---------- machine interface: effective config and editing ----------

def _leaves(d: dict, prefix: str = "") -> dict[str, object]:
    out: dict[str, object] = {}
    for k, v in d.items():
        key = f"{prefix}{k}"
        if isinstance(v, dict) and v:
            out.update(_leaves(v, key + "."))
        else:
            out[key] = v
    return out


def config_report(lesson: Lesson) -> dict:
    """Effective settings with the source of each leaf key ('default' = podcast.yaml, 'lesson' = frontmatter)."""
    overrides = {k: v for k, v in lesson.meta.items() if k in ("voice", "language", "tts", "check", "audio")}
    script_over = {k: lesson.meta[k] for k in ("audience", "length") if k in lesson.meta}
    if script_over:
        overrides["script"] = script_over
    from_lesson = set(_leaves(overrides))
    settings = {k: {"value": v, "source": "lesson" if k in from_lesson else "default"}
                for k, v in _leaves(lesson.config).items()}
    for k, v in lesson.meta.items():  # lesson-only keys (title, series, format, ...)
        if k not in ("voice", "language", "tts", "check", "audio", "audience", "length"):
            settings[k] = {"value": v, "source": "lesson"}
    voice = lesson.config.get("voice")
    wav = lesson.root / "voices" / f"{voice}.wav"
    txt = wav.with_suffix(".txt")
    rel = lambda p: str(p.relative_to(lesson.root))  # noqa: E731
    from .plan import audio_path, plan
    try:
        audio = rel(audio_path(lesson, plan(lesson)))
    except FormatError:
        audio = None  # no plan yet (no script, bad script, no voice)
    return {
        "lesson": rel(lesson.notes),
        "title": lesson.title,
        "state": lesson_status(lesson)["state"],
        "settings": dict(sorted(settings.items())),
        "voice": {"name": voice, "wav": rel(wav), "transcript": rel(txt),
                  "exists": wav.exists() and txt.exists()},
        "paths": {"notes": rel(lesson.notes), "script": rel(lesson.script_path), "audio": audio},
    }


def _set_dotted(d: dict, dotted: str, value) -> None:
    parts = dotted.split(".")
    for p in parts[:-1]:
        if not isinstance(d.get(p), dict):
            d[p] = {}
        d = d[p]
    d[parts[-1]] = value


def parse_assignments(items: list[str]) -> list[tuple[str, object]]:
    out = []
    for item in items:
        key, sep, raw = item.partition("=")
        if not sep or not key.strip():
            raise FormatError(f"'{item}' is not key=value")
        try:
            out.append((key.strip(), yaml.safe_load(raw)))
        except yaml.YAMLError as e:
            raise FormatError(f"value of {key} is not valid YAML: {e}") from e
    return out


def _rt_edit(raw: str, assignments: list[tuple[str, object]]) -> str:
    """Apply edits to YAML text in ruamel round-trip mode: comments, order and formatting survive."""
    from ruamel.yaml import YAML
    from ruamel.yaml.comments import CommentedMap

    rt = YAML()
    rt.preserve_quotes = True
    rt.width = 1000
    data = rt.load(raw) if raw.strip() else None
    if data is None:
        data = CommentedMap()
    if not isinstance(data, dict):
        raise FormatError("YAML must be a mapping")
    for k, v in assignments:
        _set_dotted(data, k, v)
    out = io.StringIO()
    rt.dump(data, out)
    return out.getvalue()


def set_values(path: Path, items: list[str], project: bool = False) -> list[str]:
    """Apply key=value edits to a lesson's frontmatter (or podcast.yaml). Returns new problems.

    The file is only left changed when the result introduces no new `check` problems.
    """
    assignments = parse_assignments(items)
    lesson_path = path.resolve()
    if lesson_path.name.endswith(SCRIPT_SUFFIX):
        lesson_path = lesson_path.with_name(lesson_path.name[: -len(SCRIPT_SUFFIX)] + ".md")
    is_lesson = lesson_path.is_file()
    before = check_lesson(Lesson.load(lesson_path)) if is_lesson else []
    if project:
        target = find_root(lesson_path) / CONFIG_NAME
        old_text = target.read_text()
        new_text = _rt_edit(old_text, assignments)
    else:
        target = lesson_path
        old_text = target.read_text()
        split_frontmatter(old_text)  # raises FormatError if the frontmatter is broken
        if old_text.startswith("---\n"):
            end = old_text.find("\n---", 4)
            new_text = "---\n" + _rt_edit(old_text[4:end], assignments) + "---" + old_text[end + 4:]
        else:
            new_text = "---\n" + _rt_edit("", assignments) + "---\n" + old_text
    target.write_text(new_text)
    try:
        after = check_lesson(Lesson.load(lesson_path)) if is_lesson else []
    except Exception as e:
        target.write_text(old_text)
        raise FormatError(f"result is invalid: {e}") from e
    new = [p for p in after if p not in before]
    if new:
        target.write_text(old_text)
    return new
