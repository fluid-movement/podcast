"""Podcast feed: build site/ (feed.xml, MP3s, cover) from rendered episodes and upload it with rclone."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import textwrap
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
from urllib.parse import quote

from .project import FormatError, collision_error, Lesson, _slug, find_lessons, lesson_status, parse_script

SITE_DIR = "site"
STATE_FILE = ".published.json"   # pubDate per episode; lives in site/ but is never uploaded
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


def collect_episodes(root: Path) -> list[Episode]:
    """One episode per lesson whose MP3 exists, whatever its state (it stays until the lesson is deleted)."""
    lessons_dir = root / "lessons"
    if not lessons_dir.is_dir():
        return []
    loaded = [Lesson.load(path) for path in find_lessons([lessons_dir])]
    clash = collision_error(loaded)
    if clash:
        raise FormatError(clash)
    episodes = []
    for lesson in loaded:
        audio = lesson.out_path
        if not audio.is_file():
            continue
        state = lesson_status(lesson)["state"]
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


def _prepare_cover(root: Path, site: Path, config: dict) -> str:
    """Write the cover into site/ under a content-hashed name and return that name."""
    custom = _pub(config).get("cover")
    tmp = site / "cover.tmp"
    if custom:
        src = root / custom
        if not src.is_file():
            raise FeedError(f"publish.cover: file {custom} not found")
        suffix = src.suffix.lower()
        shutil.copyfile(src, tmp)
    else:
        suffix = ".png"
        make_cover(_pub(config).get("title") or DEFAULTS["title"], tmp)
    name = f"cover-{_file_digest(tmp)}{suffix}"
    tmp.replace(site / name)
    return name


def _duration(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def _load_state(site: Path) -> dict:
    f = site / STATE_FILE
    if not f.exists():
        return {}
    try:
        data = json.loads(f.read_text())
    except json.JSONDecodeError as e:
        raise FeedError(f"{f} is not valid JSON ({e}); fix or delete it") from e
    return data if isinstance(data, dict) else {}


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


def build_site(root: Path, config: dict, now: datetime | None = None) -> dict:
    """Build site/ and return a summary. Needs only episodes/, lessons/ and podcast.yaml; no network."""
    base = (_pub(config).get("base_url") or "").strip().rstrip("/")
    if not base:
        raise FeedError(f"publish.base_url is not set in podcast.yaml; {README_HINT}")
    problems = check_publish(config, root)
    if problems:
        raise FeedError("fix podcast.yaml first:\n  " + "\n  ".join(problems))
    try:
        episodes = collect_episodes(root)
    except FormatError as e:
        raise FeedError(str(e)) from e

    site = root / SITE_DIR
    site.mkdir(exist_ok=True)
    state = _load_state(site)

    # pubDate is recorded the first time an episode is seen and then kept. New episodes get
    # consecutive seconds in series order so apps sort a batch the way it should be listened to.
    now = (now or datetime.now(timezone.utc)).replace(microsecond=0)
    dates: dict[str, datetime] = {}
    fresh = 0
    for ep in sorted(episodes, key=lambda e: (e.lesson.series, e.number or 0, e.lesson.slug)):
        recorded = state.get(ep.guid, {}).get("pub_date")
        if recorded:
            dates[ep.guid] = datetime.fromisoformat(recorded)
        else:
            dates[ep.guid] = now + timedelta(seconds=fresh)
            state[ep.guid] = {"pub_date": dates[ep.guid].isoformat()}
            fresh += 1

    # audio: copy new files (the name carries the content hash), drop files no episode uses any more
    wanted = {ep.rel_url for ep in episodes}
    for ep in episodes:
        dest = site / ep.rel_url
        if not dest.exists():
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ep.audio, dest)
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

    (site / FEED_FILE).write_bytes(_build_xml(config, episodes, dates, f"{base}/{cover}", base))
    (site / STATE_FILE).write_text(json.dumps(state, indent=2, sort_keys=True) + "\n")
    return {"site": str(site), "feed": str(site / FEED_FILE), "feed_url": f"{base}/{FEED_FILE}",
            "cover": cover, "episodes": len(episodes), "new_episodes": fresh,
            "items": [{"guid": e.guid, "title": e.title, "state": e.state}
                      for e in sorted(episodes, key=lambda e: e.guid)]}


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


def upload(root: Path, config: dict) -> list[list[str]]:
    """Upload site/ with rclone: audio and cover first, feed.xml last. Returns the commands run."""
    remote = require_upload_setup(config, root)
    creds = r2_credentials(root)
    env = _rclone_env(remote, creds)
    site = root / SITE_DIR
    commands = [
        ["rclone", "copy", str(site), remote, "--checksum", "--exclude", FEED_FILE, "--exclude", STATE_FILE],
        ["rclone", "copyto", str(site / FEED_FILE), _dest(remote, FEED_FILE), "--checksum"],
    ]
    for cmd in commands:
        res = subprocess.run(cmd, capture_output=True, text=True, env=env)
        if res.returncode != 0:
            detail = (res.stderr or res.stdout).strip()
            for secret in creds.values():
                detail = detail.replace(secret, "***")
            raise FeedError(f"rclone failed ({' '.join(cmd[:2])}): {detail}")
    return commands
