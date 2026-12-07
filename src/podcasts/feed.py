"""Podcast feed: build site/ (feed.xml, MP3s, cover) from rendered episodes and upload it with rclone."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import textwrap
import xml.etree.ElementTree as ET
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote

from .project import FormatError, collision_error, Lesson, _slug, find_lessons, lesson_status, parse_script

SITE_DIR = "site"
STATE_FILE = ".published.json"   # the published manifest: in the bucket next to feed.xml, cached in site/
LOCK_FILE = ".publish.lock"
FEED_FILE = "feed.xml"
COVER_SIZE = 1500                # Apple's minimum is 1400
ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM = "http://www.w3.org/2005/Atom"
_XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff\ud800-\udfff]")
README_HINT = "see 'Publish to your phone' in README.md"

DEFAULTS = {
    "title": "Audio Lessons",
    "description": "Audio lessons generated from my own notes.",
}
LANGUAGE_CODES = {"english": "en", "german": "de", "french": "fr", "spanish": "es", "italian": "it",
                  "portuguese": "pt", "dutch": "nl", "japanese": "ja", "chinese": "zh", "korean": "ko"}
PUBLISH_TEXT_KEYS = ("remote", "base_url", "title", "description", "author", "cover")
R2_KEYS = ("R2_ACCOUNT_ID", "R2_ACCESS_KEY_ID", "R2_SECRET_ACCESS_KEY")  # in .env at the repo root
R2_REMOTE = "podcastr2"  # rclone remote defined through RCLONE_CONFIG_* for the upload subprocess only


class FeedError(Exception):
    pass


def _episode_number(lesson: Lesson) -> int | None:
    n = lesson.meta.get("episode")
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 1 else None


def _clean(text: str) -> str:
    """Drop characters XML 1.0 does not allow."""
    return _XML_BAD.sub("", text)


def url_path(rel: str) -> str:
    """Percent-encode each segment of a site-relative path."""
    return "/".join(quote(seg, safe="") for seg in rel.split("/"))


@dataclass
class Episode:
    lesson: Lesson
    guid: str
    title: str
    description: str
    audio: Path          # source MP3 in episodes/
    digest: str          # content hash of the audio
    size: int
    seconds: float
    rel_url: str         # path below base_url, changes with the audio
    state: str = "done"  # lesson state: done, script-outdated, audio-outdated

    @property
    def number(self) -> int | None:
        return _episode_number(self.lesson)


def check_publish(config: dict, root: Path | None = None) -> list[str]:
    """Problems in the `publish:` block of the effective settings."""
    pub = config.get("publish")
    if pub is None:
        return []
    if not isinstance(pub, dict):
        return ["publish must be a mapping (remote, base_url, title, description, author, cover)"]
    problems = []
    for key in sorted(set(pub) - set(PUBLISH_TEXT_KEYS)):
        problems.append(f"publish.{key} is not a known setting (use: {', '.join(PUBLISH_TEXT_KEYS)})")
    for key in PUBLISH_TEXT_KEYS:
        v = pub.get(key)
        if v is not None and (not isinstance(v, str) or not v.strip()):
            problems.append(f"publish.{key} must be a text value, got {v!r}")
    url, cover = pub.get("base_url"), pub.get("cover")
    if isinstance(url, str) and url.strip() and not url.startswith(("http://", "https://")):
        problems.append(f"publish.base_url must start with https://, got {url!r}")
    if isinstance(cover, str) and cover.strip():
        if Path(cover).suffix.lower() not in (".png", ".jpg", ".jpeg"):
            problems.append(f"publish.cover must be a .png or .jpg file, got {cover!r}")
        elif root is not None and not (root / cover).is_file():
            problems.append(f"publish.cover: file {cover} not found")
    return problems


def _pub(config: dict) -> dict:
    pub = config.get("publish")
    return pub if isinstance(pub, dict) else {}


def read_env_file(path: Path) -> dict[str, str]:
    """KEY=VALUE lines from a .env file; blank lines, comments and matching quotes are handled."""
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for raw in path.read_text().splitlines():
        line = raw.strip()
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if not line or line.startswith("#"):
            continue
        key, sep, value = line.partition("=")
        if not sep:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        values[key.strip()] = value
    return values


def r2_credentials(root: Path | None) -> dict[str, str]:
    """The R2 keys that are set; values already in the process environment win over .env."""
    file_values = read_env_file(root / ".env") if root is not None else {}
    found = {}
    for key in R2_KEYS:
        value = (os.environ.get(key) or file_values.get(key) or "").strip()
        if value:
            found[key] = value
    return found


def _is_bucket_name(remote: str) -> bool:
    """`lessons` or `lessons/feed` is an R2 bucket; `name:bucket` is an rclone remote and paths are folders."""
    return bool(remote) and ":" not in remote and not remote.startswith(("/", ".", "~"))


def r2_problems(config: dict, root: Path) -> list[str]:
    """Missing R2 keys when publish is set up for R2 (names only, never values)."""
    remote = (_pub(config).get("remote") or "").strip()
    if not _is_bucket_name(remote):
        return []
    missing = [key for key in R2_KEYS if key not in r2_credentials(root)]
    if not missing:
        return []
    return [f"R2 keys missing from .env: {', '.join(missing)}; {README_HINT}"]


def language_code(language: str | None) -> str:
    lang = (language or "en").strip()
    return LANGUAGE_CODES.get(lang.lower(), lang if len(lang) <= 5 else "en")


def probe_duration(path: Path) -> float:
    try:
        res = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration",
                              "-of", "default=nw=1:nk=1", str(path)], capture_output=True, text=True, check=True)
        seconds = float(res.stdout.strip())
        if not seconds > 0 or seconds == float("inf"):
            raise ValueError(f"bad duration {res.stdout.strip()!r}")
        return seconds
    except (OSError, subprocess.CalledProcessError, ValueError) as e:
        raise FeedError(f"cannot read the duration of {path.name} with ffprobe: {e}") from e


def _file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:10]


def _description(lesson: Lesson) -> str:
    explicit = lesson.meta.get("description")
    if isinstance(explicit, str) and explicit.strip():
        return explicit.strip()
    if lesson.script_path.exists():
        sections, _ = parse_script(lesson.script_path.read_text(), strict=False)
        titles = [s.title for s in sections]
        if titles:
            return "In this episode: " + ", ".join(titles)
    return lesson.title


def episode_title(lesson: Lesson) -> str:
    n = _episode_number(lesson)
    prefix = f"{lesson.series} {n}" if n is not None else lesson.series
    return f"{prefix}: {lesson.title}"


def collect_episodes(root: Path, probe: bool = True) -> list[Episode]:
    """One episode per lesson whose MP3 exists, whatever its state (it stays until the lesson is deleted).

    probe=False skips ffprobe (seconds is 0.0): enough for guids, titles and digests."""
    lessons_dir = root / "lessons"
    if not lessons_dir.is_dir():
        return []
    loaded = [Lesson.load(path) for path in find_lessons([lessons_dir])]
    clash = collision_error(loaded)
    if clash:
        raise FormatError(clash)
    episodes = []
    for lesson in loaded:
        status = lesson_status(lesson)
        audio = lesson.root / status["audio"] if status["audio"] else None
        if audio is None or not audio.is_file():
            continue
        state = status["state"]
        seconds = 0.0
        if probe:
            try:
                seconds = probe_duration(audio)
            except FeedError as e:
                raise FeedError(f"lesson {lesson.notes.name}: {e}") from e
        digest = _file_digest(audio)
        series = _slug(lesson.series)
        episodes.append(Episode(
            lesson=lesson, guid=f"{series}/{lesson.slug}", title=episode_title(lesson),
            description=_description(lesson), audio=audio, digest=digest, size=audio.stat().st_size,
            seconds=seconds, rel_url=f"episodes/{series}/{_slug(lesson.slug)}-{digest}.mp3", state=state))
    return episodes


def make_cover(title: str, out: Path) -> None:
    """A plain square cover with the feed title, in Pillow's built-in font."""
    from PIL import Image, ImageDraw, ImageFont

    size = COVER_SIZE
    img = Image.new("RGB", (size, size), (24, 38, 64))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, size - 40, size, size], fill=(240, 180, 60))
    font_size = 190
    while True:
        font = ImageFont.load_default(size=font_size)
        lines = textwrap.wrap(title, width=max(6, int(size * 0.8 / (font_size * 0.5)))) or [title]
        widths = [draw.textlength(line, font=font) for line in lines]
        height = font_size * 1.25 * len(lines)
        if (max(widths) <= size * 0.84 and height <= size * 0.7) or font_size <= 40:
            break
        font_size -= 10
    y = (size - height) / 2
    for line, w in zip(lines, widths):
        draw.text(((size - w) / 2, y), line, font=font, fill=(255, 255, 255))
        y += font_size * 1.25
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG")


def _copy_hashed(src: Path, dest_dir: Path) -> tuple[Path, str, int]:
    """Copy src into dest_dir atomically; returns (temp file, sha256[:10], size) of the bytes actually copied."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    size = 0
    fd, tmp = tempfile.mkstemp(dir=dest_dir, prefix=".copy-", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as out, src.open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                h.update(block)
                size += len(block)
                out.write(block)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
    return Path(tmp), h.hexdigest()[:10], size


def _install(tmp: Path, dest: Path, size: int) -> None:
    """Move a verified temp copy to dest, unless dest already holds the same bytes (name = content hash)."""
    if dest.is_file() and dest.stat().st_size == size and _file_digest(dest) == _file_digest(tmp):
        tmp.unlink()
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp.replace(dest)


def _write_atomic(path: Path, data: bytes) -> None:
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".write-", suffix=".tmp")
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    Path(tmp).replace(path)


def _prepare_cover(root: Path, site: Path, config: dict) -> str:
    """Write the cover into site/ under a content-hashed name and return that name."""
    custom = _pub(config).get("cover")
    if custom:
        src = root / custom
        if not src.is_file():
            raise FeedError(f"publish.cover: file {custom} not found")
        suffix = src.suffix.lower()
        tmp, digest, size = _copy_hashed(src, site)
    else:
        suffix = ".png"
        gen_dir = Path(tempfile.mkdtemp(dir=site, prefix=".cover-"))
        try:
            make_cover(_pub(config).get("title") or DEFAULTS["title"], gen_dir / "cover.png")
            tmp, digest, size = _copy_hashed(gen_dir / "cover.png", site)
        finally:
            shutil.rmtree(gen_dir, ignore_errors=True)
    name = f"cover-{digest}{suffix}"
    _install(tmp, site / name, size)
    return name


def _duration(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


class Manifest:
    """What is published: per GUID the pubDate and audio file, plus the cover file name."""

    def __init__(self, episodes: dict[str, dict] | None = None, cover: str | None = None):
        self.episodes = episodes or {}     # guid -> {"pub_date": iso text, "audio": rel path or None}
        self.cover = cover

    def files(self) -> set[str]:
        out = {e["audio"] for e in self.episodes.values() if e.get("audio")}
        if self.cover:
            out.add(self.cover)
        return out

    def dumps(self) -> bytes:
        data = {"version": 1, "cover": self.cover, "episodes": self.episodes}
        return (json.dumps(data, indent=2, sort_keys=True) + "\n").encode()


def _safe_name(value: str) -> bool:
    return bool(value) and not value.startswith("/") and ".." not in value.split("/") and "\\" not in value


def parse_manifest(text: str, where: str, legacy_ok: bool = False) -> Manifest:
    """Parse a manifest; `where` names the file in error messages. legacy_ok accepts the old {guid: {pub_date}} shape."""
    def bad(what: str) -> FeedError:
        return FeedError(f"{where} is malformed: {what}; fix or delete it")

    try:
        data = json.loads(text)
    except json.JSONDecodeError as e:
        raise bad(f"not valid JSON ({e})") from e
    if not isinstance(data, dict):
        raise bad("expected a JSON object")
    if legacy_ok and "episodes" not in data and "version" not in data:
        data = {"episodes": data}
    episodes = data.get("episodes")
    if not isinstance(episodes, dict):
        raise bad("'episodes' must be an object")
    clean: dict[str, dict] = {}
    for guid, entry in episodes.items():
        if not isinstance(entry, dict):
            raise bad(f"episodes[{guid!r}] must be an object")
        date = entry.get("pub_date")
        if not isinstance(date, str):
            raise bad(f"episodes[{guid!r}].pub_date must be a date string, got {date!r}")
        try:
            parsed = datetime.fromisoformat(date)
        except ValueError:
            raise bad(f"episodes[{guid!r}].pub_date {date!r} is not an ISO date") from None
        if parsed.tzinfo is None:
            raise bad(f"episodes[{guid!r}].pub_date {date!r} has no time zone")
        audio = entry.get("audio")
        if audio is not None and (not isinstance(audio, str) or not _safe_name(audio)
                                  or not audio.startswith("episodes/")):
            raise bad(f"episodes[{guid!r}].audio must be a path below episodes/, got {audio!r}")
        clean[guid] = {"pub_date": date, "audio": audio}
    cover = data.get("cover")
    if cover is not None and (not isinstance(cover, str) or not _safe_name(cover) or "/" in cover):
        raise bad(f"'cover' must be a file name, got {cover!r}")
    return Manifest(clean, cover)


def load_cached_manifest(site: Path) -> Manifest | None:
    """The manifest as last published from this machine (site/.published.json), or None."""
    f = site / STATE_FILE
    if not f.is_file():
        return None
    try:
        return parse_manifest(f.read_text(), str(f), legacy_ok=True)
    except OSError as e:
        raise FeedError(f"cannot read {f}: {e}") from e


@contextmanager
def site_lock(site: Path):
    """One feed build or publish at a time (OS-level lock on site/.publish.lock)."""
    site.mkdir(parents=True, exist_ok=True)
    with (site / LOCK_FILE).open("a") as fh:
        try:
            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise FeedError("publish already running (another 'podcast feed' or 'podcast publish' holds "
                            f"{site / LOCK_FILE}); wait for it to finish") from None
        yield


def _build_xml(config: dict, episodes: list[Episode], dates: dict[str, datetime], cover_url: str,
               base: str) -> bytes:
    ET.register_namespace("itunes", ITUNES)
    ET.register_namespace("atom", ATOM)
    pub = _pub(config)
    title = pub.get("title") or DEFAULTS["title"]
    description = pub.get("description") or DEFAULTS["description"]
    author = pub.get("author") or (config.get("audio") or {}).get("artist") or DEFAULTS["title"]

    def it(tag: str) -> str:
        return f"{{{ITUNES}}}{tag}"

    rss = ET.Element("rss", {"version": "2.0"})
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = title
    ET.SubElement(ch, f"{{{ATOM}}}link", {"href": f"{base}/{FEED_FILE}", "rel": "self",
                                          "type": "application/rss+xml"})
    ET.SubElement(ch, "link").text = base + "/"
    ET.SubElement(ch, "description").text = description
    ET.SubElement(ch, "language").text = language_code(config.get("language"))
    img = ET.SubElement(ch, "image")
    ET.SubElement(img, "url").text = cover_url
    ET.SubElement(img, "title").text = title
    ET.SubElement(img, "link").text = base + "/"
    ET.SubElement(ch, it("author")).text = author
    ET.SubElement(ch, it("summary")).text = description
    ET.SubElement(ch, it("image"), {"href": cover_url})
    ET.SubElement(ch, it("explicit")).text = "false"
    ET.SubElement(ch, it("type")).text = "episodic"
    ET.SubElement(ch, it("category"), {"text": "Education"})
    for ep in sorted(episodes, key=lambda e: dates[e.guid], reverse=True):
        item = ET.SubElement(ch, "item")
        ET.SubElement(item, "title").text = ep.title
        ET.SubElement(item, "description").text = ep.description
        ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = ep.guid
        ET.SubElement(item, "pubDate").text = format_datetime(dates[ep.guid])
        ET.SubElement(item, "enclosure", {"url": f"{base}/{url_path(ep.rel_url)}", "length": str(ep.size),
                                          "type": "audio/mpeg"})
        ET.SubElement(item, it("duration")).text = _duration(ep.seconds)
        ET.SubElement(item, it("explicit")).text = "false"
        ET.SubElement(item, it("episodeType")).text = "full"
        if ep.number is not None:
            ET.SubElement(item, it("episode")).text = str(ep.number)
    for el in rss.iter():
        if el.text:
            el.text = _clean(el.text)
        for k, v in list(el.attrib.items()):
            el.attrib[k] = _clean(v)
    ET.indent(rss)
    return ET.tostring(rss, encoding="utf-8", xml_declaration=True) + b"\n"


def _episodes_for(root: Path, config: dict, probe: bool = True) -> tuple[str, list[Episode]]:
    base = (_pub(config).get("base_url") or "").strip().rstrip("/")
    if not base:
        raise FeedError(f"publish.base_url is not set in podcast.yaml; {README_HINT}")
    problems = check_publish(config, root)
    if problems:
        raise FeedError("fix podcast.yaml first:\n  " + "\n  ".join(problems))
    try:
        return base, collect_episodes(root, probe)
    except FormatError as e:
        raise FeedError(str(e)) from e


def _assign_dates(episodes: list[Episode], manifest: Manifest, now: datetime | None) -> tuple[dict, int]:
    """pubDate comes from the manifest; new episodes get consecutive seconds in series order, so apps
    sort a batch the way it should be listened to."""
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    dates: dict[str, datetime] = {}
    fresh = 0
    for ep in sorted(episodes, key=lambda e: (e.lesson.series, e.number or 0, e.lesson.slug)):
        recorded = manifest.episodes.get(ep.guid)
        if recorded:
            dates[ep.guid] = datetime.fromisoformat(recorded["pub_date"])
        else:
            dates[ep.guid] = now + timedelta(seconds=fresh)
            fresh += 1
    return dates, fresh


def _build_locked(root: Path, config: dict, base: str, episodes: list[Episode], manifest: Manifest,
                  now: datetime | None) -> dict:
    site = root / SITE_DIR
    dates, fresh = _assign_dates(episodes, manifest, now)

    # audio: copy every file atomically; name, size and hash come from the bytes actually copied
    for ep in episodes:
        series = _slug(ep.lesson.series)
        try:
            tmp, digest, size = _copy_hashed(ep.audio, site / "episodes" / series)
            ep.digest, ep.size = digest, size
            ep.rel_url = f"episodes/{series}/{_slug(ep.lesson.slug)}-{digest}.mp3"
            _install(tmp, site / ep.rel_url, size)
        except OSError as e:
            raise FeedError(f"cannot copy {ep.audio.name} into site/: {e}") from e
    wanted = {ep.rel_url for ep in episodes}
    ep_dir = site / "episodes"
    if ep_dir.is_dir():
        for f in ep_dir.rglob("*"):
            if f.is_file() and f.relative_to(site).as_posix() not in wanted:
                f.unlink()
        for d in sorted((p for p in ep_dir.rglob("*") if p.is_dir()), reverse=True):
            if not any(d.iterdir()):
                d.rmdir()

    cover = _prepare_cover(root, site, config)
    for old in site.glob("cover-*"):
        if old.name != cover:
            old.unlink()

    _write_atomic(site / FEED_FILE, _build_xml(config, episodes, dates, f"{base}/{cover}", base))
    new = Manifest({ep.guid: {"pub_date": dates[ep.guid].isoformat(), "audio": ep.rel_url} for ep in episodes},
                   cover)
    updated = sum(1 for ep in episodes
                  if (manifest.episodes.get(ep.guid) or {}).get("audio") not in (None, ep.rel_url))
    return {"site": str(site), "feed": str(site / FEED_FILE), "feed_url": f"{base}/{FEED_FILE}",
            "cover": cover, "episodes": len(episodes), "new_episodes": fresh, "updated_episodes": updated,
            "items": [{"guid": e.guid, "title": e.title, "state": e.state}
                      for e in sorted(episodes, key=lambda e: e.guid)],
            "_manifest": new}


def build_site(root: Path, config: dict, now: datetime | None = None) -> dict:
    """Preview: build site/ offline with provisional dates for new episodes. Records no dates."""
    base, episodes = _episodes_for(root, config)
    site = root / SITE_DIR
    with site_lock(site):
        manifest = load_cached_manifest(site) or Manifest()
        summary = _build_locked(root, config, base, episodes, manifest, now)
    summary.pop("_manifest")
    return summary


def unpublished_changes(root: Path, config: dict) -> dict:
    """Compare the lessons with the last published manifest (cached in site/; offline).

    {"published": bool, "new": [{guid, title}], "changed": [{guid, title}], "removed": [{guid}]};
    changed means the audio differs from the published one, removed means the lesson or its MP3 is gone.
    """
    _, episodes = _episodes_for(root, config, probe=False)  # durations are not needed here
    manifest = load_cached_manifest(root / SITE_DIR)
    known = manifest.episodes if manifest else {}
    new, changed = [], []
    for ep in sorted(episodes, key=lambda e: e.guid):
        old = known.get(ep.guid)
        if old is None:
            new.append({"guid": ep.guid, "title": ep.title})
        elif old.get("audio") != ep.rel_url:
            changed.append({"guid": ep.guid, "title": ep.title})
    have = {ep.guid for ep in episodes}
    removed = [{"guid": g} for g in sorted(known) if g not in have]
    return {"published": manifest is not None, "new": new, "changed": changed, "removed": removed}


def _dest(remote: str, name: str) -> str:
    return remote + name if remote.endswith((":", "/")) else f"{remote}/{name}"


def require_upload_setup(config: dict, root: Path) -> str:
    """The rclone destination, or a FeedError saying what is missing (checked before anything is built)."""
    remote = (_pub(config).get("remote") or "").strip()
    if not remote:
        raise FeedError(f"publish.remote is not set in podcast.yaml; {README_HINT}")
    if not (_pub(config).get("base_url") or "").strip():
        raise FeedError(f"publish.base_url is not set in podcast.yaml; {README_HINT}")
    if not shutil.which("rclone"):
        raise FeedError(f"rclone is not installed (brew install rclone); {README_HINT}")
    if _is_bucket_name(remote):
        creds = r2_credentials(root)
        missing = [key for key in R2_KEYS if key not in creds]
        if missing:
            raise FeedError(f"publish.remote {remote!r} is an R2 bucket, but these keys are missing from .env: "
                            f"{', '.join(missing)}; {README_HINT}")
        return f"{R2_REMOTE}:{remote}"
    return remote


def _rclone_env(remote: str, creds: dict[str, str]) -> dict[str, str]:
    """The environment for rclone. The R2 remote is defined here for the subprocess only; no config file is touched."""
    env = dict(os.environ)
    if remote.startswith(f"{R2_REMOTE}:"):
        prefix = f"RCLONE_CONFIG_{R2_REMOTE.upper()}_"
        env.update({
            prefix + "TYPE": "s3",
            prefix + "PROVIDER": "Cloudflare",
            prefix + "ACCESS_KEY_ID": creds["R2_ACCESS_KEY_ID"],
            prefix + "SECRET_ACCESS_KEY": creds["R2_SECRET_ACCESS_KEY"],
            prefix + "ENDPOINT": f"https://{creds['R2_ACCOUNT_ID']}.r2.cloudflarestorage.com",
            prefix + "NO_CHECK_BUCKET": "true",  # a token limited to one bucket cannot create buckets
        })
    return env


def _run_rclone(cmd: list[str], env: dict, creds: dict[str, str], ok: tuple[int, ...] = (0,)):
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, env=env)
    except OSError as e:
        raise FeedError(f"cannot run rclone: {e}") from e
    if res.returncode not in ok:
        detail = (res.stderr or res.stdout).strip()
        for secret in creds.values():
            detail = detail.replace(secret, "***")
        raise FeedError(f"rclone failed ({' '.join(cmd[:2])}): {detail}")
    return res


def _fetch_text(remote: str, name: str, env: dict, creds: dict[str, str], site: Path) -> str | None:
    """A small file from the bucket; None when it is not there. Any other rclone failure raises."""
    with tempfile.TemporaryDirectory(dir=site, prefix=".fetch-") as tmp:
        dest = Path(tmp) / name
        _run_rclone(["rclone", "copyto", _dest(remote, name), str(dest)], env, creds, ok=(0, 3, 4))
        return dest.read_text() if dest.is_file() else None


def _fetch_manifest(remote: str, env: dict, creds: dict[str, str], site: Path) -> Manifest | None:
    """The manifest in the bucket; None when there is none yet."""
    text = _fetch_text(remote, STATE_FILE, env, creds, site)
    return None if text is None else parse_manifest(text, _dest(remote, STATE_FILE))


def _manifest_from_feed(text: str, where: str) -> Manifest:
    """Recover GUID -> pubDate from a live feed.xml, so no published episode is ever re-dated."""
    from email.utils import parsedate_to_datetime

    try:
        root = ET.fromstring(text.encode())
    except ET.ParseError as e:
        raise FeedError(f"{where} exists but cannot be parsed ({e}); fix or delete it, "
                        "publish will not re-date published episodes") from e
    episodes: dict[str, dict] = {}
    for item in root.iter("item"):
        guid, date = item.findtext("guid"), item.findtext("pubDate")
        try:
            when = parsedate_to_datetime(date or "")
        except (TypeError, ValueError):
            when = None
        if not guid or when is None or when.tzinfo is None:
            raise FeedError(f"{where} has an item without a usable guid and pubDate ({guid!r}, {date!r}); "
                            "fix or delete it, publish will not re-date published episodes")
        episodes[guid] = {"pub_date": when.isoformat(), "audio": None}
    return Manifest(episodes)


def _files_from(site: Path, names: list[str]) -> Path:
    fd, tmp = tempfile.mkstemp(dir=site, prefix=".files-", suffix=".txt")
    with os.fdopen(fd, "w") as f:
        f.write("".join(n + "\n" for n in names))
    return Path(tmp)


def publish_site(root: Path, config: dict, now: datetime | None = None) -> dict:
    """Build and upload. Order: audio and cover, feed.xml, manifest, then prune files only the old manifest used."""
    remote = require_upload_setup(config, root)
    base, episodes = _episodes_for(root, config)
    creds = r2_credentials(root)
    env = _rclone_env(remote, creds)
    site = root / SITE_DIR
    with site_lock(site):
        previous = _fetch_manifest(remote, env, creds, site)
        seeded = previous is None
        if seeded:  # no manifest in the bucket: a live feed.xml still holds the dates, else a local cache seeds
            live = _fetch_text(remote, FEED_FILE, env, creds, site)
            previous = (_manifest_from_feed(live, _dest(remote, FEED_FILE)) if live is not None
                        else load_cached_manifest(site))
        else:  # a publish that failed after the feed went out left episodes in feed.xml the manifest never saw
            live = _fetch_text(remote, FEED_FILE, env, creds, site)
            if live is not None:
                try:
                    for guid, entry in _manifest_from_feed(live, _dest(remote, FEED_FILE)).episodes.items():
                        previous.episodes.setdefault(guid, entry)
                except FeedError:
                    pass  # an unusable live feed is replaced by this publish; the manifest has the dates
        summary = _build_locked(root, config, base, episodes, previous or Manifest(), now)
        new: Manifest = summary.pop("_manifest")
        listing = _files_from(site, sorted(new.files()))
        try:
            _run_rclone(["rclone", "copy", str(site), remote, "--checksum", "--files-from", str(listing)],
                        env, creds)
        finally:
            listing.unlink(missing_ok=True)
        _run_rclone(["rclone", "copyto", str(site / FEED_FILE), _dest(remote, FEED_FILE), "--checksum"], env, creds)
        staged = site / (STATE_FILE + ".new")
        try:
            staged.write_bytes(new.dumps())
            _run_rclone(["rclone", "copyto", str(staged), _dest(remote, STATE_FILE), "--checksum"], env, creds)
            staged.replace(site / STATE_FILE)
        finally:
            staged.unlink(missing_ok=True)
        stale = [] if seeded or previous is None else sorted(previous.files() - new.files())
        if stale:
            gone = _files_from(site, stale)
            try:
                _run_rclone(["rclone", "delete", remote, "--files-from", str(gone)], env, creds)
            finally:
                gone.unlink(missing_ok=True)
    summary |= {"remote": remote, "published": True, "pruned": stale}
    return summary
