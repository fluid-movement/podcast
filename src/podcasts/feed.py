"""The feed itself: episodes from lessons, the cover, feed.xml out and the live feed.xml back in. No network."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
import textwrap
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import format_datetime, parsedate_to_datetime
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from .project import FormatError, Lesson, find_lessons, id_error, lesson_status, parse_script
from .pubsettings import DEFAULTS, FeedError, check_publish, pub, publish_env_problems  # noqa: F401 (re-exported)

FEED_FILE = "feed.xml"
COVER_SIZE = 1500                # Apple's minimum is 1400
ITUNES = "http://www.itunes.com/dtds/podcast-1.0.dtd"
ATOM = "http://www.w3.org/2005/Atom"
WEBSUB_HUB = "https://pubsubhubbub.appspot.com/"  # podcast apps subscribe here and are told of each publish
PODCAST_NS = "https://podcastindex.org/namespace/1.0"
CHAPTERS_TYPE = "application/json+chapters"
CHAPTERS_VERSION = "1.2.0"
PUB_NS = "https://podcasts.invalid/ns/publish/1"   # our own namespace: <pub:retired key= at=/>
_XML_BAD = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿\ud800-\udfff]")
LANGUAGE_CODES = {"english": "en", "german": "de", "french": "fr", "spanish": "es", "italian": "it",
                  "portuguese": "pt", "dutch": "nl", "japanese": "ja", "chinese": "zh", "korean": "ko"}


def _episode_number(lesson: Lesson) -> int | None:
    n = lesson.meta.get("episode")
    return n if isinstance(n, int) and not isinstance(n, bool) and n >= 1 else None


def clean(text: str) -> str:
    """Drop characters XML 1.0 does not allow."""
    return _XML_BAD.sub("", text)


def url_path(rel: str) -> str:
    """Percent-encode each segment of a bucket-relative path."""
    return "/".join(quote(seg, safe="") for seg in rel.split("/"))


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


def read_chapters(path: Path) -> list[tuple[float, str]]:
    """The MP3's embedded chapters (start seconds, title), ascending; empty when it has none."""
    try:
        res = subprocess.run(["ffprobe", "-v", "error", "-show_chapters", "-of", "json", str(path)],
                             capture_output=True, text=True, check=True)
        found = json.loads(res.stdout or "{}").get("chapters") or []
        chapters = [(round(float(c["start_time"]), 3), str((c.get("tags") or {}).get("title") or "").strip())
                    for c in found]
    except (OSError, subprocess.CalledProcessError, ValueError, KeyError, TypeError, AttributeError) as e:
        raise FeedError(f"cannot read the chapters of {path.name} with ffprobe: {e}") from e
    chapters.sort(key=lambda c: c[0])
    return [(start, title or f"Chapter {i}") for i, (start, title) in enumerate(chapters, 1)]


def chapters_json(chapters: list[tuple[float, str]]) -> bytes:
    """podcast:chapters JSON (JSON Chapters 1.2.0), deterministic so its size is stable between publishes."""
    body = {"version": CHAPTERS_VERSION,
            "chapters": [{"startTime": int(s) if s == int(s) else s, "title": clean(t)} for s, t in chapters]}
    return json.dumps(body, ensure_ascii=False, indent=1).encode() + b"\n"


def chapters_key(audio_key: str) -> str:
    """The chapters object named after its MP3: episodes/<id>-<sha10>.chapters.json."""
    return audio_key.removesuffix(".mp3") + ".chapters.json"


def file_digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()[:10]


def duration_text(seconds: float) -> str:
    s = round(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}"


def description_of(lesson: Lesson) -> str:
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


@dataclass
class Episode:
    lesson: Lesson
    guid: str
    title: str
    description: str
    audio: Path          # the lesson's current MP3 in episodes/, uploaded from there
    digest: str          # content hash of the audio
    size: int
    key: str             # bucket object name: episodes/<id>-<sha10>.mp3
    seconds: float = 0.0
    state: str = "done"  # lesson state: done, audio-outdated, ...
    chapters: bytes | None = None   # chapters JSON derived from the MP3 (publish fills it); None: no chapters

    @property
    def chapters_key(self) -> str | None:
        return chapters_key(self.key) if self.chapters else None

    @property
    def number(self) -> int | None:
        return _episode_number(self.lesson)

    @property
    def rel_url(self) -> str:
        return self.key


def load_lessons(root: Path) -> list[Lesson]:
    """Every lesson of the project; ids must be unique."""
    lessons_dir = root / "lessons"
    if not lessons_dir.is_dir():
        return []
    loaded = [Lesson.load(path) for path in find_lessons([lessons_dir])]
    clash = id_error(loaded)
    if clash:
        raise FormatError(clash)
    return loaded


def collect_episodes(root: Path, probe: bool = True, lessons: list[Lesson] | None = None) -> list[Episode]:
    """One episode per lesson whose MP3 exists, whatever its state (it stays until the lesson is deleted).

    probe=False skips ffprobe (seconds is 0.0): enough for guids, titles and digests."""
    loaded = load_lessons(root) if lessons is None else lessons
    episodes = []
    for lesson in loaded:
        status = lesson_status(lesson)
        audio = lesson.root / status["audio"] if status["audio"] else None
        if audio is None or not audio.is_file():
            continue
        seconds = 0.0
        if probe:
            try:
                seconds = probe_duration(audio)
            except FeedError as e:
                raise FeedError(f"lesson {lesson.notes.name}: {e}") from e
        digest = file_digest(audio)
        episodes.append(Episode(lesson=lesson, guid=lesson.key, title=episode_title(lesson),
                                description=description_of(lesson), audio=audio, digest=digest,
                                size=audio.stat().st_size, key=f"episodes/{lesson.key}-{digest}.mp3",
                                seconds=seconds, state=status["state"]))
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


def prepare_cover(root: Path, config: dict, scratch: Path) -> tuple[Path, str]:
    """The cover file to upload and its content-hashed object name (cover-<sha10>.<ext>)."""
    custom = pub(config).get("cover")
    if custom:
        src = root / custom
        if not src.is_file():
            raise FeedError(f"publish.cover: file {custom} not found")
        return src, f"cover-{file_digest(src)}{src.suffix.lower()}"
    src = scratch / "cover.png"
    make_cover(pub(config).get("title") or DEFAULTS["title"], src)
    return src, f"cover-{file_digest(src)}.png"


# ---------- channel settings ----------

def channel_fields(config: dict) -> dict[str, str]:
    """The channel texts feed.xml carries, as written to the XML."""
    block = pub(config)
    title = block.get("title") or DEFAULTS["title"]
    return {
        "title": clean(title),
        "description": clean(block.get("description") or DEFAULTS["description"]),
        "author": clean(block.get("author") or (config.get("audio") or {}).get("artist") or DEFAULTS["title"]),
        "language": clean(language_code(config.get("language"))),
    }


def key_of_url(url: str | None, base: str) -> str | None:
    """The bucket object an enclosure or cover URL points at, judged by its path below the base URL."""
    if not url:
        return None
    base_path = urlparse(base).path.rstrip("/")
    path = urlparse(url).path
    if base_path and not path.startswith(base_path + "/"):
        return None
    return unquote(path[len(base_path) + 1:]) or None


# ---------- building feed.xml ----------

def _it(tag: str) -> str:
    return f"{{{ITUNES}}}{tag}"


def _register() -> None:
    ET.register_namespace("itunes", ITUNES)
    ET.register_namespace("atom", ATOM)
    ET.register_namespace("pub", PUB_NS)
    ET.register_namespace("podcast", PODCAST_NS)


def item_element(ep: Episode, date: datetime, base: str, duration: str) -> ET.Element:
    item = ET.Element("item")
    ET.SubElement(item, "title").text = ep.title
    ET.SubElement(item, "description").text = ep.description
    ET.SubElement(item, "guid", {"isPermaLink": "false"}).text = ep.guid
    ET.SubElement(item, "pubDate").text = format_datetime(date)
    ET.SubElement(item, "enclosure", {"url": f"{base}/{url_path(ep.key)}", "length": str(ep.size),
                                      "type": "audio/mpeg"})
    ET.SubElement(item, _it("duration")).text = duration
    ET.SubElement(item, _it("explicit")).text = "false"
    ET.SubElement(item, _it("episodeType")).text = "full"
    if ep.number is not None:
        ET.SubElement(item, _it("episode")).text = str(ep.number)
    if ep.chapters_key:
        ET.SubElement(item, f"{{{PODCAST_NS}}}chapters", {"url": f"{base}/{url_path(ep.chapters_key)}",
                                                          "type": CHAPTERS_TYPE})
    return item


def build_xml(config: dict, base: str, items: list[tuple[datetime, ET.Element]], cover_key: str,
              retired: dict[str, datetime]) -> bytes:
    """feed.xml: channel, the retired objects and the items newest first. base: public URL of the prefix."""
    _register()
    cover_url = f"{base}/{url_path(cover_key)}"
    fields = channel_fields(config)
    rss = ET.Element("rss", {"version": "2.0"})
    ch = ET.SubElement(rss, "channel")
    ET.SubElement(ch, "title").text = fields["title"]
    ET.SubElement(ch, f"{{{ATOM}}}link", {"href": f"{base}/{FEED_FILE}", "rel": "self",
                                          "type": "application/rss+xml"})
    ET.SubElement(ch, f"{{{ATOM}}}link", {"href": WEBSUB_HUB, "rel": "hub"})
    ET.SubElement(ch, "link").text = base + "/"
    ET.SubElement(ch, "description").text = fields["description"]
    ET.SubElement(ch, "language").text = fields["language"]
    img = ET.SubElement(ch, "image")
    ET.SubElement(img, "url").text = cover_url
    ET.SubElement(img, "title").text = fields["title"]
    ET.SubElement(img, "link").text = base + "/"
    ET.SubElement(ch, _it("author")).text = fields["author"]
    ET.SubElement(ch, _it("summary")).text = fields["description"]
    ET.SubElement(ch, _it("image"), {"href": cover_url})
    ET.SubElement(ch, _it("explicit")).text = "false"
    ET.SubElement(ch, _it("type")).text = "episodic"
    ET.SubElement(ch, _it("category"), {"text": "Education"})
    for key, at in sorted(retired.items()):
        ET.SubElement(ch, f"{{{PUB_NS}}}retired", {"key": key, "at": at.astimezone(timezone.utc).isoformat()})
    for _, item in sorted(items, key=lambda pair: pair[0], reverse=True):
        ch.append(item)
    for el in rss.iter():
        if el.text:
            el.text = clean(el.text)
        for k, v in list(el.attrib.items()):
            el.attrib[k] = clean(v)
    ET.indent(rss)
    out = ET.tostring(rss, encoding="utf-8", xml_declaration=True) + b"\n"
    if b"xmlns:podcast=" not in out:  # the channel always declares the namespace, chapters or not
        out = out.replace(b"<rss ", f'<rss xmlns:podcast="{PODCAST_NS}" '.encode(), 1)
    return out


# ---------- reading the live feed.xml ----------

@dataclass
class LiveItem:
    guid: str
    date: datetime
    element: ET.Element
    key: str | None      # the bucket object of its enclosure
    chapters_key: str | None = None   # the bucket object of its podcast:chapters JSON

    def text(self, tag: str) -> str | None:
        return self.element.findtext(tag)


@dataclass
class LiveFeed:
    items: dict[str, LiveItem] = field(default_factory=dict)
    retired: dict[str, datetime] = field(default_factory=dict)
    cover_key: str | None = None
    channel: ET.Element | None = None

    def keys(self) -> set[str]:
        """Objects the live feed references: enclosures, chapters and the cover."""
        out = {i.key for i in self.items.values() if i.key}
        out |= {i.chapters_key for i in self.items.values() if i.chapters_key}
        if self.cover_key:
            out.add(self.cover_key)
        return out


def parse_live(text: str, where: str, base: str) -> LiveFeed:
    """Parse the live feed.xml. Anything unusable raises: publish never re-dates what it cannot read."""
    def bad(what: str) -> FeedError:
        return FeedError(f"{where} exists but cannot be used: {what}; publish refuses rather than re-date "
                         "published episodes (restore the file or delete everything under the prefix)")

    try:
        root = ET.fromstring(text.encode())
    except ET.ParseError as e:
        raise bad(f"cannot be parsed ({e})") from e
    channel = root.find("channel")
    if root.tag != "rss" or channel is None:
        raise bad("not an RSS feed")
    live = LiveFeed(channel=channel)
    for item in channel.findall("item"):
        guid, date = item.findtext("guid"), item.findtext("pubDate")
        try:
            when = parsedate_to_datetime(date or "")
        except (TypeError, ValueError):
            when = None
        if not guid or when is None or when.tzinfo is None:
            raise bad(f"an item has no usable guid and pubDate ({guid!r}, {date!r})")
        if guid in live.items:
            raise bad(f"guid {guid!r} appears twice")
        enc = item.find("enclosure")
        chap = item.find(f"{{{PODCAST_NS}}}chapters")
        live.items[guid] = LiveItem(guid, when, item, key_of_url(enc.get("url") if enc is not None else None, base),
                                    key_of_url(chap.get("url") if chap is not None else None, base))
    for el in channel.findall(f"{{{PUB_NS}}}retired"):
        try:
            at = datetime.fromisoformat(el.get("at") or "")
        except ValueError:
            raise bad(f"retired entry {el.get('key')!r} has no valid date ({el.get('at')!r})") from None
        if at.tzinfo is None or not el.get("key"):
            raise bad(f"retired entry {el.get('key')!r} has no valid date ({el.get('at')!r})")
        live.retired[el.get("key")] = at
    cover = channel.find(_it("image"))
    live.cover_key = key_of_url(cover.get("href") if cover is not None else None, base)
    return live
