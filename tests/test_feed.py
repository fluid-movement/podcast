"""Publish and feed: contents, the live feed as the only state, the protocol steps, guards. No network.

Real rclone against a local folder (the bucket prefix); fake MP3s; failures are injected by skipping an rclone step.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import parse_qs, unquote

import pytest
import yaml
from typer.testing import CliRunner

from podcasts import feed as feed_mod
from podcasts import page
from podcasts import publish as publish_mod
from podcasts import remote as remote_mod
from podcasts.cli import app
from audio_helpers import drop_audio, put_audio
from podcasts.project import Lesson, _slug, check_lesson

runner = CliRunner()
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
PUBNS = "{" + feed_mod.PUB_NS + "}"
T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
PREFIX = "https://pub-x.r2.dev/"
PODCAST = "{" + feed_mod.PODCAST_NS + "}"
CHAPS: dict[bytes, list[tuple[float, str]]] = {}   # audio bytes -> the chapters its fake MP3 "embeds"
needs_rclone = pytest.mark.skipif(not shutil.which("rclone"), reason="rclone not installed")


def _lesson(root: Path, slug: str, title: str, episode: int, audio: bytes, extra: str = "",
            series: str = "Elasticsearch") -> Lesson:
    d = root / "lessons" / "es"
    d.mkdir(parents=True, exist_ok=True)
    notes = d / f"{slug}.md"
    notes.write_text(f'---\nid: {_slug(series)}-{_slug(slug)}\ntitle: "{title}"\nseries: {series}\nepisode: {episode}\n{extra}---\n\nNotes & <more>.\n')
    (d / f"{slug}.script.md").write_text("## Finding documents\n\nHello there.\n\n## Scoring\n\nMore speech.\n")
    lesson = Lesson.load(notes)
    put_audio(lesson, audio)
    return lesson


S3_URL = "https://acct123.r2.cloudflarestorage.com/lessons"
ENV = {"S3_URL": S3_URL, "PUBLIC_URL": PREFIX, "S3_ACCESS_KEY_ID": "kid-secret-1",
       "S3_SECRET_ACCESS_KEY": "sak-secret-2"}


def _edit_env(root: Path, **values) -> None:
    """Rewrite the project's .env; a None value removes the key."""
    from podcasts.pubsettings import read_env_file

    env = read_env_file(root / ".env") | values
    (root / ".env").write_text("".join(f"{k}={v}\n" for k, v in env.items() if v is not None))


def _edit_config(root: Path, **publish) -> None:
    cfg = yaml.safe_load((root / "podcast.yaml").read_text())
    cfg["publish"].update(publish)
    (root / "podcast.yaml").write_text(yaml.safe_dump(cfg))


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "voices").mkdir()
    (tmp_path / "voices" / "v1.wav").write_bytes(b"wav")
    (tmp_path / "voices" / "v1.txt").write_text("Ref.\n")
    cfg = yaml.safe_load((Path(__file__).parents[1] / "podcast.yaml").read_text())
    cfg.pop("pronunciations", None)
    cfg["voice"] = "v1"
    cfg["publish"] = {"title": "My <Lessons> & more", "author": "Me"}
    (tmp_path / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    for key in (*ENV, "PODCAST_PUBLISH_DIR"):
        monkeypatch.delenv(key, raising=False)
    _edit_env(tmp_path, **ENV)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(feed_mod, "probe_duration", lambda p: 754.4)
    CHAPS.clear()
    monkeypatch.setattr(feed_mod, "read_chapters", lambda p: CHAPS.get(p.read_bytes(), []))
    return tmp_path


def _local_remote(root: Path) -> Path:
    dest = root.parent / (root.name + "-bucket")
    dest.mkdir(exist_ok=True)
    _edit_env(root, PODCAST_PUBLISH_DIR=str(dest))
    return dest


def _publish(root: Path, now=T0, remove: bool = False) -> dict:
    cfg = yaml.safe_load((root / "podcast.yaml").read_text())
    return publish_mod.publish(root, cfg, now=now, remove=remove)


def _dry(root: Path) -> dict:
    cfg = yaml.safe_load((root / "podcast.yaml").read_text())
    return publish_mod.dry_run(root, cfg)


def _live(dest: Path) -> ET.Element:
    return ET.parse(dest / "feed.xml").getroot()


def _items(dest: Path) -> dict[str, ET.Element]:
    return {i.findtext("guid"): i for i in _live(dest).iter("item")}


def _files(dest: Path) -> set[str]:
    return {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}


def _enclosure_key(item: ET.Element) -> str:
    return unquote(item.find("enclosure").get("url").removeprefix(PREFIX))


def _retired(dest: Path) -> dict[str, str]:
    return {e.get("key"): e.get("at") for e in _live(dest).iter(PUBNS + "retired")}


def _complete(dest: Path) -> bool:
    """Every enclosure and the cover of the live feed exist in the bucket."""
    root = _live(dest)
    urls = [e.get("url") for e in root.iter("enclosure")] + [root.find("channel/" + ITUNES + "image").get("href")]
    return all((dest / unquote(u.removeprefix(PREFIX))).is_file() for u in urls)


class Inject:
    """Replace subprocess.run: rclone commands matching (operation, target) are skipped and report failure."""

    def __init__(self, monkeypatch, op: str | None = None, target: str = "", nth: int = 0,
                 stderr: str = "injected failure"):
        self.op, self.target, self.nth, self.stderr = op, target, nth, stderr
        self.calls: list[list[str]] = []
        self.skipped: list[list[str]] = []
        self.matches = 0
        self.real = subprocess.run
        monkeypatch.setattr(subprocess, "run", self)

    def __call__(self, cmd, **kw):
        if cmd[0] != "rclone":
            return self.real(cmd, **kw)
        self.calls.append(cmd)
        if self.op and cmd[1] == self.op and self.target in (cmd[3] if cmd[1] == "copyto" else cmd[-1]):
            self.matches += 1
            if self.matches == self.nth + 1:
                self.skipped.append(cmd)
                return subprocess.CompletedProcess(cmd, 1, "", self.stderr)  # the step itself never runs
        return self.real(cmd, **kw)

    def ops(self) -> list[str]:
        return [c[1] for c in self.calls]

    def undo(self, monkeypatch):
        monkeypatch.setattr(subprocess, "run", self.real)


# ---------- feed contents ----------

@needs_rclone
def test_feed_contents(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "How Elasticsearch finds your documents", 1, b"audio-one",
            "description: A tour & <overview>.\n")
    _lesson(project, "02-score", "Scoring", 2, b"audio-two")
    summary = _publish(project)
    assert summary["episodes"] == 2 and summary["feed_url"] == PREFIX + "feed.xml"

    root = _live(dest)
    assert root.tag == "rss" and root.get("version") == "2.0"
    ch = root.find("channel")
    assert ch.findtext("title") == "My <Lessons> & more"
    assert ch.findtext("language") == "en"
    assert ch.findtext(ITUNES + "author") == "Me"
    assert ch.findtext(ITUNES + "explicit") == "false" and ch.findtext(ITUNES + "type") == "episodic"
    assert ch.findtext("description")
    cover = ch.find(ITUNES + "image").get("href")
    assert cover.startswith(PREFIX + "cover-") and ch.findtext("image/url") == cover

    items = _items(dest)
    one = items["elasticsearch-01-find"]
    assert one.findtext("title") == "Elasticsearch 1: How Elasticsearch finds your documents"
    assert one.findtext("description") == "A tour & <overview>."
    enc = one.find("enclosure")
    assert enc.get("type") == "audio/mpeg" and enc.get("length") == str(len(b"audio-one"))
    assert enc.get("url").startswith(PREFIX + "episodes/elasticsearch-01-find-")
    assert (dest / _enclosure_key(one)).read_bytes() == b"audio-one"
    assert one.findtext(ITUNES + "duration") == "0:12:34"
    assert one.find("guid").get("isPermaLink") == "false"
    # no description key: the script's chapter headings
    assert items["elasticsearch-02-score"].findtext("description") == "In this episode: Finding documents, Scoring"
    # the cover is square and big enough
    from PIL import Image
    w, h = Image.open(dest / cover.removeprefix(PREFIX)).size
    assert w == h >= 1400
    # the live feed is the only state: nothing else in the bucket, no local copy or site/ folder
    assert _files(dest) == {"feed.xml", "index.html", cover.removeprefix(PREFIX), _enclosure_key(one),
                            _enclosure_key(items["elasticsearch-02-score"])}
    assert not (project / "site").exists() and not (project / ".published.json").exists()


@needs_rclone
def test_enclosures_upload_straight_from_episodes_and_feed_has_no_cache(project, monkeypatch):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"a")
    inject = Inject(monkeypatch)
    _publish(project)
    puts = [c for c in inject.calls if c[1] == "copyto"]
    audio = [c for c in puts if c[3].startswith(str(dest / "episodes"))]
    assert len(audio) == 1 and Path(audio[0][2]).parent == project / "episodes"
    assert Path(audio[0][2]).name.startswith(f"{lesson.id}.") and audio[0][2].endswith(".mp3")
    feed_put = [c for c in puts if c[3].endswith("/feed.xml")][-1]
    assert ["--header-upload", "Cache-Control: no-cache"] == feed_put[4:6]
    assert feed_put == puts[-2]  # the feed goes after every object it references, the landing page after it
    page_put = puts[-1]
    assert page_put[3].endswith("/index.html") and "Cache-Control: no-cache" in page_put
    assert "Content-Type: text/html; charset=utf-8" in page_put


def test_outdated_lessons_stay_in_the_feed_with_their_current_mp3(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    stale = _lesson(project, "02-score", "B", 2, b"b")
    _publish(project)
    stale.script_path.write_text("## Changed\n\nNow different.\n")  # audio no longer matches the script
    cfg = yaml.safe_load((project / "podcast.yaml").read_text())
    cfg["audio"] = {**(cfg.get("audio") or {}), "artist": "Someone else"}  # global audio change
    (project / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    _publish(project, now=T0 + timedelta(days=1))
    assert set(_items(dest)) == {"elasticsearch-01-find", "elasticsearch-02-score"} and _complete(dest)


def test_outdated_and_never_published_mp3_is_shipped(project):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"first render")
    lesson.script_path.write_text("## Changed\n\nNow different.\n")  # outdated before it was ever published
    assert Lesson.load(lesson.notes) and lesson_state(lesson) == "audio-outdated"
    _publish(project)
    item = _items(dest)["elasticsearch-01-find"]
    assert (dest / _enclosure_key(item)).read_bytes() == b"first render"


def lesson_state(lesson: Lesson) -> str:
    from podcasts.project import lesson_status
    return lesson_status(Lesson.load(lesson.notes))["state"]


def test_live_lesson_without_mp3_keeps_live_item_verbatim(project):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    before = ET.tostring(_items(dest)["elasticsearch-01-find"])
    drop_audio(lesson)
    out = _publish(project, now=T0 + timedelta(days=3))
    assert ET.tostring(_items(dest)["elasticsearch-01-find"]) == before and out["pruned"] == []
    assert _complete(dest)


def test_control_characters_and_self_link(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "Bad\\x0bTitle\\x01", 1, b"a")
    _publish(project)
    link = _live(dest).find("channel/{http://www.w3.org/2005/Atom}link")
    assert link.get("rel") == "self" and link.get("href") == PREFIX + "feed.xml"
    assert "BadTitle" in _items(dest)["elasticsearch-01-find"].findtext("title")


def test_url_path_encodes_segments():
    assert feed_mod.url_path("episodes/a b/c?d#e&f-é.mp3") == "episodes/a%20b/c%3Fd%23e%26f-%C3%A9.mp3"


def test_key_of_url_follows_the_path_below_base_url():
    assert feed_mod.key_of_url("https://h/feed/episodes/a%20b.mp3", "https://h/feed") == "episodes/a b.mp3"
    assert feed_mod.key_of_url("https://other/episodes/x.mp3", "https://h") == "episodes/x.mp3"
    assert feed_mod.key_of_url("https://h/elsewhere/x.mp3", "https://h/feed") is None


def test_unreadable_mp3_names_the_lesson(project, monkeypatch):
    _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")

    def boom(p):
        raise feed_mod.FeedError(f"cannot read the duration of {p.name} with ffprobe: bad")
    monkeypatch.setattr(feed_mod, "probe_duration", boom)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "01-find.md" in res.output and "Traceback" not in res.output


def test_custom_cover(project):
    from PIL import Image
    dest = _local_remote(project)
    Image.new("RGB", (1400, 1400), "red").save(project / "mine.png")
    _edit_config(project, cover="mine.png")
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    covers = [f for f in _files(dest) if f.startswith("cover-")]
    assert len(covers) == 1 and Image.open(dest / covers[0]).getpixel((5, 5)) == (255, 0, 0)


def test_check_validates_publish_and_description(project):
    lesson = _lesson(project, "01-find", "A", 1, b"a", "description: ''\n")
    assert any("description must be non-empty" in p for p in check_lesson(lesson))
    ok = _lesson(project, "02-x", "B", 2, b"b", "description: fine\n")
    assert check_lesson(ok) == []

    _edit_config(project, remote="lessons", base_url="https://x", prefix="/feed/", cover="missing.png", bogus=1,
                 title=5)
    text = "\n".join(check_lesson(Lesson.load(ok.notes)))
    for needle in ("publish.remote is not a known setting: set S3_URL in .env",
                   "publish.base_url is not a known setting: set PUBLIC_URL in .env", "publish.prefix must be",
                   "publish.cover: file", "publish.bogus", "publish.title"):
        assert needle in text


def test_feed_command_is_gone(project):
    res = runner.invoke(app, ["feed"])
    assert res.exit_code != 0 and "No such command" in res.output


# ---------- protocol ----------

@needs_rclone
def test_protocol_order_on_first_publish_and_on_an_update(project, monkeypatch):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    inject = Inject(monkeypatch)
    _publish(project)
    kinds = [(c[1], Path(c[3]).name if c[1] == "copyto" else "") for c in inject.calls]
    # list, cover, an empty feed (nothing to lose on interruption), audio, the feed last; no cat, no delete
    assert [k[0] for k in kinds] == ["lsjson", "copyto", "copyto", "copyto", "copyto", "copyto"]
    assert kinds[1][1].startswith("cover-") and kinds[2][1] == "feed.xml"
    assert kinds[3][1].startswith("elasticsearch-01-find-") and kinds[4][1] == "feed.xml"
    assert kinds[5][1] == "index.html"

    put_audio(lesson, b"second")
    inject.calls.clear()
    _publish(project, now=T0 + timedelta(days=1))
    assert [c[1] for c in inject.calls] == ["lsjson", "cat", "copyto", "copyto", "copyto"]  # superseded audio is not deleted yet
    assert _complete(dest) and len(_retired(dest)) == 1


@needs_rclone
def test_rerender_keeps_guid_and_pubdate_changes_url_and_old_object_waits_seven_days(project):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    _publish(project)
    before = _items(dest)["elasticsearch-01-find"]
    old_key = _enclosure_key(before)

    put_audio(lesson, b"second render")
    _lesson(project, "02-score", "B", 2, b"b")
    _publish(project, now=T0 + timedelta(days=3))
    items = _items(dest)
    after = items["elasticsearch-01-find"]
    assert after.findtext("pubDate") == before.findtext("pubDate")
    assert _enclosure_key(after) != old_key
    assert items["elasticsearch-02-score"].findtext("pubDate") != after.findtext("pubDate")
    assert old_key in _files(dest) and list(_retired(dest)) == [old_key]  # apps may still hold the old feed

    _publish(project, now=T0 + timedelta(days=3, hours=167))   # 6 days 23 hours after it was retired
    assert old_key in _files(dest)
    _publish(project, now=T0 + timedelta(days=10))             # 7 days after
    assert old_key not in _files(dest) and not _retired(dest) and _complete(dest)


@needs_rclone
def test_leftovers_of_a_failed_publish_and_foreign_objects_are_pruned_by_listing(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    (dest / "episodes" / "left-over-0123456789.mp3").write_bytes(b"x")  # uploaded, never referenced
    (dest / "notes.txt").write_text("under the prefix, so ours to prune")
    out = _publish(project, now=T0 + timedelta(minutes=1))
    assert sorted(out["pruned"]) == ["episodes/left-over-0123456789.mp3", "notes.txt"]
    assert _complete(dest) and "notes.txt" not in _files(dest)


@needs_rclone
def test_old_cover_is_retired_too(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    cover = next(f for f in _files(dest) if f.startswith("cover-"))
    _edit_config(project, title="Another title")
    _publish(project, now=T0 + timedelta(days=1))
    assert cover in _files(dest) and cover in _retired(dest)
    _publish(project, now=T0 + timedelta(days=8, minutes=1))
    assert cover not in _files(dest)


@needs_rclone
def test_new_batch_gets_now_plus_i_seconds_in_series_order(project):
    dest = _local_remote(project)
    _lesson(project, "02-score", "B", 2, b"b")
    _lesson(project, "01-find", "A", 1, b"a")
    _lesson(project, "01-k", "K", 1, b"k", series="Kafka")
    _publish(project)
    dates = {g: datetime.strptime(i.findtext("pubDate"), "%a, %d %b %Y %H:%M:%S %z") for g, i in _items(dest).items()}
    assert dates["elasticsearch-01-find"] == T0
    assert dates["elasticsearch-02-score"] == T0 + timedelta(seconds=1)
    assert dates["kafka-01-k"] == T0 + timedelta(seconds=2)
    titles = [i.findtext("title") for i in _live(dest).iter("item")]
    assert titles == ["Kafka 1: K", "Elasticsearch 2: B", "Elasticsearch 1: A"]  # newest first


@needs_rclone
def test_publish_refuses_when_the_newest_live_date_is_far_in_the_future(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    text = (dest / "feed.xml").read_text()
    date = _items(dest)["elasticsearch-01-find"].findtext("pubDate")
    from email.utils import format_datetime
    files = _files(dest)
    (dest / "feed.xml").write_text(text.replace(date, format_datetime(T0 + timedelta(days=1, hours=1))))
    with pytest.raises(feed_mod.FeedError, match="ahead"):
        _publish(project)
    assert _files(dest) == files
    (dest / "feed.xml").write_text(text.replace(date, format_datetime(T0 + timedelta(hours=23))))
    _publish(project)  # a day ahead at most is fine


@needs_rclone
def test_dates_of_live_episodes_come_from_the_live_feed(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    first = _items(dest)["elasticsearch-01-find"].findtext("pubDate")
    _lesson(project, "02-score", "B", 2, b"b")
    _publish(project, now=T0 + timedelta(days=9))
    items = _items(dest)
    assert items["elasticsearch-01-find"].findtext("pubDate") == first
    assert items["elasticsearch-02-score"].findtext("pubDate") != first


# ---------- what lsjson says ----------

@needs_rclone
def test_lsjson_failure_refuses_and_changes_nothing(project, monkeypatch):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    inject = Inject(monkeypatch, "lsjson")
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "injected failure" in json.loads(res.stdout)["error"]
    assert inject.ops() == ["lsjson"] and not _files(dest)


@needs_rclone
def test_missing_prefix_refuses_instead_of_assuming_a_first_publish(project):
    _local_remote(project)
    _edit_env(project, PODCAST_PUBLISH_DIR=str(project / "does-not-exist"))
    _lesson(project, "01-find", "A", 1, b"a")
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "lsjson" in json.loads(res.stdout)["error"]


@needs_rclone
def test_empty_prefix_is_a_first_publish(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    assert _dry(project)["published"] is False
    _publish(project)
    assert "feed.xml" in _files(dest)


@needs_rclone
def test_feed_lost_with_episode_objects_refuses_and_a_restored_feed_keeps_dates(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    saved = (dest / "feed.xml").read_bytes()
    first = _items(dest)["elasticsearch-01-find"].findtext("pubDate")
    (dest / "feed.xml").unlink()
    before = _files(dest)
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "feed lost" in json.loads(res.stdout)["error"]
    assert _files(dest) == before  # nothing uploaded, nothing deleted
    (dest / "feed.xml").write_bytes(saved)
    _publish(project, now=T0 + timedelta(days=30))
    assert _items(dest)["elasticsearch-01-find"].findtext("pubDate") == first


@needs_rclone
@pytest.mark.parametrize("bad, needle", [
    ("<rss><broken", "cannot be parsed"),
    ("<html/>", "not an RSS feed"),
    ("<rss><channel><item><guid>g</guid></item></channel></rss>", "no usable guid and pubDate"),
    ("<rss><channel><item><guid>g</guid><pubDate>yesterday</pubDate></item></channel></rss>", "no usable guid"),
    ("<rss><channel><item><guid>g</guid><pubDate>Thu, 01 Jan 2026 12:00:00 GMT</pubDate></item>"
     "<item><guid>g</guid><pubDate>Thu, 01 Jan 2026 12:00:00 GMT</pubDate></item></channel></rss>", "twice"),
])
def test_unusable_live_feed_refuses(project, bad, needle):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    (dest / "feed.xml").write_text(bad)
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and needle in json.loads(res.stdout)["error"]
    assert (dest / "feed.xml").read_text() == bad and _files(dest) == {"feed.xml"}


# ---------- lessons that are gone ----------

@needs_rclone
def test_removed_lessons_leave_the_feed_only_with_remove(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    gone = _lesson(project, "02-score", "B", 2, b"b")
    _publish(project)
    gone.notes.unlink()
    gone.script_path.unlink()
    live = (dest / "feed.xml").read_bytes()

    res = runner.invoke(app, ["publish", "--json"])
    err = json.loads(res.stdout)["error"]
    assert res.exit_code == 1 and "elasticsearch-02-score" in err and "--remove" in err
    assert (dest / "feed.xml").read_bytes() == live
    assert _dry(project)["removed"] == [{"guid": "elasticsearch-02-score", "title": "Elasticsearch 2: B"}]

    res = runner.invoke(app, ["publish", "--remove", "--json"])
    assert res.exit_code == 0, res.output
    assert set(_items(dest)) == {"elasticsearch-01-find"} and _complete(dest)


# ---------- failures at each rclone step ----------

STEPS = [("lsjson", "", 0), ("cat", "", 0), ("copyto", "episodes/", 0), ("copyto", "cover-", 0),
         ("copyto", "feed.xml", 0), ("deletefile", "", 0)]


@needs_rclone
@pytest.mark.parametrize("op, target, nth", STEPS)
def test_interrupted_publish_leaves_a_complete_feed_and_the_retry_repairs(project, monkeypatch, op, target, nth):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    _publish(project)
    (dest / "episodes" / "stray-0123456789.mp3").write_bytes(b"x")  # something to delete in the last step
    old_feed = (dest / "feed.xml").read_bytes()
    put_audio(lesson, b"second render")
    _lesson(project, "02-score", "B", 2, b"b")
    _edit_config(project, title="Another title")  # a new cover is uploaded as well
    inject = Inject(monkeypatch, op, target, nth)
    with pytest.raises(feed_mod.FeedError, match="injected failure"):
        _publish(project, now=T0 + timedelta(days=1))
    assert len(inject.skipped) == 1
    assert _complete(dest)  # previous or new feed, either way every enclosure exists
    assert ((dest / "feed.xml").read_bytes() == old_feed) == (op != "deletefile")  # the new feed is live only after its PUT
    inject.undo(monkeypatch)
    out = _publish(project, now=T0 + timedelta(days=2))
    assert set(_items(dest)) == {"elasticsearch-01-find", "elasticsearch-02-score"} and _complete(dest)
    assert "episodes/stray-0123456789.mp3" not in _files(dest) and out["published"]


@needs_rclone
@pytest.mark.parametrize("op, target, nth", [("lsjson", "", 0), ("copyto", "feed.xml", 0), ("copyto", "episodes/", 0),
                                              ("copyto", "cover-", 0), ("copyto", "feed.xml", 1)])
def test_interrupted_first_publish_is_repaired_by_the_next(project, monkeypatch, op, target, nth):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    inject = Inject(monkeypatch, op, target, nth)
    with pytest.raises(feed_mod.FeedError, match="injected failure"):
        _publish(project)
    assert not (dest / "feed.xml").exists() or _complete(dest)
    inject.undo(monkeypatch)
    _publish(project)  # never "feed lost": a first publish puts an empty feed live before any audio
    assert set(_items(dest)) == {"elasticsearch-01-find"} and _complete(dest)


# ---------- dry run ----------

@needs_rclone
def test_dry_run_reports_new_changed_removed_against_the_live_feed(project):
    dest = _local_remote(project)
    a = _lesson(project, "01-find", "A", 1, b"a")
    b = _lesson(project, "02-score", "B", 2, b"b")
    out = json.loads(runner.invoke(app, ["publish", "--dry-run", "--json"]).stdout)
    assert out["published"] is False and [e["guid"] for e in out["new"]] == ["elasticsearch-01-find",
                                                                             "elasticsearch-02-score"]
    assert not _files(dest)  # nothing uploaded

    _publish(project)
    empty = {"published": True, "new": [], "changed": [], "removed": [], "feed": []}
    assert _dry(project) == empty  # no unpublished changes right after a publish

    put_audio(a, b"a re-rendered")
    b.notes.unlink()
    b.script_path.unlink()
    _lesson(project, "03-new", "C", 3, b"c")
    out = json.loads(runner.invoke(app, ["publish", "--dry-run", "--json"]).stdout)
    assert out["changed"] == [{"guid": "elasticsearch-01-find", "title": "Elasticsearch 1: A", "fields": ["audio"]}]
    assert [e["guid"] for e in out["new"]] == ["elasticsearch-03-new"]
    assert [e["guid"] for e in out["removed"]] == ["elasticsearch-02-score"]


@needs_rclone
def test_dry_run_sees_title_description_and_cover_changes(project):
    _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    text = lesson.notes.read_text()
    lesson.notes.write_text(text.replace('title: "A"', 'title: "A better title"')
                            .replace("episode: 1\n", "episode: 1\ndescription: New words\n"))
    changed = _dry(project)["changed"]
    assert changed[0]["fields"] == ["title", "description"]
    _publish(project, now=T0 + timedelta(days=1))
    assert _dry(project)["changed"] == []

    _edit_config(project, title="Another title")  # the generated cover carries the title
    out = _dry(project)
    assert "cover" in out["feed"] and "title" in out["feed"] and not out["changed"]
    _publish(project, now=T0 + timedelta(days=2))
    assert _dry(project)["feed"] == []


def test_dry_run_offline_is_a_clear_error(project, monkeypatch):
    _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    Inject(monkeypatch, "lsjson", stderr="dial tcp: lookup x.r2.cloudflarestorage.com: no such host")
    res = runner.invoke(app, ["publish", "--dry-run", "--json"])
    assert res.exit_code == 1 and json.loads(res.stdout)["error"].startswith("offline")
    Inject(monkeypatch, "lsjson", stderr="AccessDenied: bad key")
    res = runner.invoke(app, ["publish", "--dry-run", "--json"])
    assert res.exit_code == 1 and not json.loads(res.stdout)["error"].startswith("offline")


def test_dry_run_never_runs_ffprobe(project, monkeypatch):
    _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")

    def boom(path):
        raise AssertionError("ffprobe must not run for a dry run")

    monkeypatch.setattr(feed_mod, "probe_duration", boom)
    assert len(_dry(project)["new"]) == 1


# ---------- guards ----------

@needs_rclone
def test_publish_refuses_on_check_problems_and_duplicate_ids(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    twin = _lesson(project, "02-twin", "B", 2, b"b")
    twin.notes.write_text(twin.notes.read_text().replace("elasticsearch-02-twin", "elasticsearch-01-find"))
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "elasticsearch-01-find" in json.loads(res.stdout)["error"]
    twin.notes.write_text(twin.notes.read_text().replace("elasticsearch-01-find", "elasticsearch-02-twin")
                          .replace('title: "B"', "title: "))
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "title" in json.loads(res.stdout)["error"]
    assert not _files(dest)


@needs_rclone
def test_second_concurrent_publish_fails_fast(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    with publish_mod.publish_lock(str(dest)):
        res = runner.invoke(app, ["publish", "--json"])
        assert res.exit_code == 1 and "publish already running" in json.loads(res.stdout)["error"]
        assert not _files(dest)
    assert runner.invoke(app, ["publish"]).exit_code == 0  # released afterwards


def test_lock_is_keyed_by_the_resolved_prefix(tmp_path):
    (tmp_path / "b").mkdir()
    a = publish_mod.lock_path(str(tmp_path / "b"))
    assert a == publish_mod.lock_path(str(tmp_path / "x" / ".." / "b"))
    assert a != publish_mod.lock_path("r2:lessons") != publish_mod.lock_path("r2:lessons/feed")


def test_publish_failures_are_clear(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    monkeypatch.setattr(shutil, "which", lambda n: None)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "rclone is not installed" in res.output
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/" + n)
    _edit_env(project, **dict.fromkeys(ENV))
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "publish is not set up" in res.output and "README" in res.output
    _edit_env(project, **ENV | {"PUBLIC_URL": None})
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "publish keys missing from .env: PUBLIC_URL" in res.output
    _edit_env(project, **ENV | {"S3_URL": None})
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "publish keys missing from .env: S3_URL" in res.output


def test_expected_failures_are_json_errors_without_traceback(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    monkeypatch.setattr(shutil, "which", lambda n: None)
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "rclone is not installed" in json.loads(res.stdout)["error"]
    (project / "podcast.yaml").write_text("publish: [unclosed")
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "error" in json.loads(res.stdout) and "Traceback" not in res.output


# ---------- stable identity and status ----------

def _status(lesson_path) -> str:
    from podcasts.project import lesson_status
    return lesson_status(Lesson.load(lesson_path))["state"]


def _set_inputs(lesson: Lesson) -> None:
    lesson.script_path.write_text(f"---\nid: {lesson.id}\ninputs: {lesson.script_inputs}\n---\n\n## A\n\nHello there.\n")
    put_audio(lesson, b"mp3")


def test_feed_only_edit_keeps_lesson_done(project):
    lesson = _lesson(project, "01-a", "A", 1, b"mp3")
    _set_inputs(lesson)
    assert _status(lesson.notes) == "done"
    lesson.notes.write_text(lesson.notes.read_text().replace("episode: 1\n", "episode: 1\ndescription: Hi\n"))
    assert _status(lesson.notes) == "done"
    lesson.notes.write_text(lesson.notes.read_text().replace("Notes &", "Other notes &"))
    assert _status(lesson.notes) == "script-outdated"


def test_slug_transliterates_accents_and_keeps_ascii():
    from podcasts.project import _slug
    assert _slug("Élastic") == "elastic"
    assert _slug("Café Münch") == "cafe-munch"
    assert _slug("Elasticsearch") == "elasticsearch"
    assert _slug("Foo  Bar!") == "foo-bar"
    assert _slug("日本語") == "misc"


def _plain(root: Path, rel: str, series: str, extra: str = "") -> Path:
    path = root / "lessons" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nid: {_slug(series)}-{_slug(rel)}\ntitle: T\nseries: {series}\n{extra}---\n\nBody.\n")
    return path


def _check_json(root: Path):
    res = runner.invoke(app, ["check", "--json"])
    return res, json.loads(res.stdout)


def test_check_rejects_bad_episodes(project):
    for i, v in enumerate(['"1"', "1.0", "true", "0", "-2"]):
        _plain(project, f"s{i}/01-x.md", f"S{i}", f"episode: {v}\n")
    _plain(project, "ok/01-x.md", "Ok", "episode: 3\n")
    _, out = _check_json(project)
    for i in range(5):
        assert any("episode must be" in p for p in out[f"lessons/s{i}/01-x.md"]), i
    assert not any("episode" in p for p in out["lessons/ok/01-x.md"])


def test_check_warns_about_duplicate_episodes(project):
    _plain(project, "s/01-a.md", "S", "episode: 1\n")
    _plain(project, "s/02-b.md", "S", "episode: 1\n")
    _, out = _check_json(project)
    assert any("episode 1 more than once" in w for w in out["_warnings"])


S3_VALUES = {"S3_URL": "https://s3.example.de/lessons", "PUBLIC_URL": PREFIX,
             "S3_ACCESS_KEY_ID": "key-id-secret", "S3_SECRET_ACCESS_KEY": "sec-value-xyz"}


@pytest.fixture
def no_s3_env(monkeypatch):
    for key in (*S3_VALUES, "S3_REGION", "R2_S3_URL", "R2_PUBLIC_URL", "R2_ACCESS_KEY_ID",
                "R2_SECRET_ACCESS_KEY", "PODCAST_PUBLISH_DIR"):
        monkeypatch.delenv(key, raising=False)


def _write_env(root: Path, **values) -> None:
    (root / ".env").write_text("".join(f"{k}={v}\n" for k, v in values.items()))




class FakeRclone:
    """An empty bucket: lsjson lists nothing, every other command succeeds without doing anything."""

    def __init__(self):
        self.calls: list[list[str]] = []
        self.envs: list[dict | None] = []

    def __call__(self, cmd, **kw):
        if cmd[0] != "rclone":
            raise AssertionError(f"unexpected command {cmd}")
        self.calls.append(cmd)
        self.envs.append(kw.get("env"))
        return subprocess.CompletedProcess(cmd, 0, "[]" if cmd[1] == "lsjson" else "", "")


@pytest.fixture
def fake(monkeypatch):
    f = FakeRclone()
    monkeypatch.setattr(subprocess, "run", f)
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/" + n)
    monkeypatch.setattr(publish_mod, "notify_hub", lambda url: "notified")  # a fake bucket has a fake hub
    return f


def test_s3_bucket_from_env_file(project, fake, no_s3_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, **S3_VALUES)
    _edit_config(project, prefix="feed")
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 0, res.output
    out = json.loads(res.stdout)
    assert out["remote"] == "podcasts3:lessons/feed" and out["feed_url"] == "https://pub-x.r2.dev/feed/feed.xml"
    assert fake.calls[0][-1] == "podcasts3:lessons/feed" and fake.calls[-1][3] == "podcasts3:lessons/feed/index.html"
    assert fake.calls[-2][3] == "podcasts3:lessons/feed/feed.xml"
    env = fake.envs[0]
    assert env["RCLONE_CONFIG_PODCASTS3_TYPE"] == "s3"
    assert env["RCLONE_CONFIG_PODCASTS3_PROVIDER"] == "Other"
    assert env["RCLONE_CONFIG_PODCASTS3_ACCESS_KEY_ID"] == "key-id-secret"
    assert env["RCLONE_CONFIG_PODCASTS3_SECRET_ACCESS_KEY"] == "sec-value-xyz"
    assert env["RCLONE_CONFIG_PODCASTS3_ENDPOINT"] == "https://s3.example.de"
    # secrets go through the environment only, never the command line, and no config file is named
    for cmd in fake.calls:
        assert not any(v in " ".join(cmd) for v in S3_VALUES.values())
        assert "--config" not in cmd
    assert "sec-value-xyz" not in res.output


def test_process_environment_overrides_env_file(project, fake, no_s3_env, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, **S3_VALUES)
    monkeypatch.setenv("S3_SECRET_ACCESS_KEY", "from-process")
    assert runner.invoke(app, ["publish"]).exit_code == 0
    assert fake.envs[0]["RCLONE_CONFIG_PODCASTS3_SECRET_ACCESS_KEY"] == "from-process"


def test_missing_s3_keys_are_named_without_values(project, fake, no_s3_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, S3_URL=S3_VALUES["S3_URL"], S3_ACCESS_KEY_ID="key-id-secret")
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "PUBLIC_URL, S3_SECRET_ACCESS_KEY" in res.output and "README" in res.output
    assert "key-id-secret" not in res.output and "acct123" not in res.output
    assert not fake.calls  # nothing is built or listed when the setup is incomplete

    res = runner.invoke(app, ["check"])
    assert res.exit_code == 1 and "S3_SECRET_ACCESS_KEY" in res.output and "README" in res.output
    assert "key-id-secret" not in res.output

    _write_env(project, **S3_VALUES)
    assert runner.invoke(app, ["check"]).exit_code == 0


def test_rclone_error_redacts_secrets(project, monkeypatch, no_s3_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, **S3_VALUES)
    monkeypatch.setattr(shutil, "which", lambda n: "/usr/bin/" + n)

    def leaky(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 1, "", "auth failed for sec-value-xyz at acct123.r2")

    monkeypatch.setattr(subprocess, "run", leaky)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "rclone failed" in res.output
    assert "sec-value-xyz" not in res.output and "***" in res.output


@pytest.mark.parametrize("url, error", [
    ("https://s3.example.de/lessons", None),
    ("https://s3.example.de/lessons/", None),
    ("https://acct123.r2.cloudflarestorage.com/lessons", None),
    ("https://s3.example.de:8443/lessons", None),
    ("http://s3.example.de/lessons", "must be https://"),
    ("https:///lessons", "must be https://"),
    ("https://s3.example.de", "has no bucket"),
    ("https://s3.example.de/lessons/feed", "must end at the bucket"),
    ("https://s3.example.de/lessons?x=1", "nothing after the bucket"),
])
def test_s3_url_gives_endpoint_and_bucket(url, error):
    from podcasts.pubsettings import parse_s3_url

    if error is None:
        endpoint, bucket = parse_s3_url(url)
        assert bucket == "lessons" and endpoint == url.split("/lessons")[0]
    else:
        with pytest.raises(ValueError, match=error) as e:
            parse_s3_url(url)
        assert "example" not in str(e.value)


def test_region_is_passed_to_rclone_only_when_set(project, fake, no_s3_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, **S3_VALUES)
    runner.invoke(app, ["publish", "--dry-run", "--json"])
    assert "RCLONE_CONFIG_PODCASTS3_REGION" not in fake.envs[0]
    _write_env(project, **S3_VALUES, S3_REGION="eu-central")
    runner.invoke(app, ["publish", "--dry-run", "--json"])
    assert fake.envs[-1]["RCLONE_CONFIG_PODCASTS3_REGION"] == "eu-central"


def test_old_r2_keys_name_their_replacement(project, fake, no_s3_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, R2_S3_URL="https://acct123.r2.cloudflarestorage.com/lessons", R2_PUBLIC_URL=PREFIX,
               R2_ACCESS_KEY_ID="key-id-secret", R2_SECRET_ACCESS_KEY="sec-value-xyz")
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and not fake.calls
    assert "R2_S3_URL is now S3_URL" in res.output and "R2_SECRET_ACCESS_KEY is now S3_SECRET_ACCESS_KEY" in res.output
    assert "acct123" not in res.output and "sec-value-xyz" not in res.output


@needs_rclone
def test_prefix_places_objects_and_urls_below_it(project):
    dest = _local_remote(project)
    (dest / "feed").mkdir()  # a local folder must exist; an R2 prefix needs nothing
    _edit_config(project, prefix="feed")
    _lesson(project, "01-find", "A", 1, b"a")
    summary = _publish(project)
    assert summary["feed_url"] == "https://pub-x.r2.dev/feed/feed.xml"
    assert "feed.xml" in _files(dest / "feed")
    enclosure = ET.parse(dest / "feed" / "feed.xml").find("channel/item/enclosure").get("url")
    assert enclosure.startswith("https://pub-x.r2.dev/feed/episodes/")


def test_bad_env_values_are_named_but_never_printed(project):
    lesson = _lesson(project, "01-find", "A", 1, b"a")
    _edit_env(project, S3_URL="https://acct123.r2.cloudflarestorage.com", PUBLIC_URL="pub-x.r2.dev",
              S3_SECRET_ACCESS_KEY=None)
    text = "\n".join(check_lesson(Lesson.load(lesson.notes)))
    assert "publish keys missing from .env: S3_SECRET_ACCESS_KEY" in text
    assert "S3_URL in .env has no bucket" in text and "PUBLIC_URL in .env must be" in text
    assert "acct123" not in text and "pub-x" not in text and "kid-secret-1" not in text
    _edit_env(project, **dict.fromkeys(ENV))
    assert check_lesson(Lesson.load(lesson.notes)) == []  # nothing set: publish is simply not set up


# ---------- podcast:chapters ----------

ABOUT = [(0.0, "Finding documents"), (95.5, "Scoring"), (200.0, "Wrap-up")]


def _chapters_key(item: ET.Element) -> str:
    return unquote(item.find(PODCAST + "chapters").get("url").removeprefix(PREFIX))


@needs_rclone
def test_chapters_json_tag_and_namespace(project, monkeypatch):
    dest = _local_remote(project)
    CHAPS[b"audio-one"] = ABOUT
    _lesson(project, "01-find", "A", 1, b"audio-one")
    _lesson(project, "02-score", "B", 2, b"no chapters here")
    inject = Inject(monkeypatch)
    _publish(project)
    items = _items(dest)
    one, two = items["elasticsearch-01-find"], items["elasticsearch-02-score"]
    tag = one.find(PODCAST + "chapters")
    assert tag.get("type") == "application/json+chapters"
    key = _chapters_key(one)
    assert key == _enclosure_key(one).removesuffix(".mp3") + ".chapters.json"
    doc = json.loads((dest / key).read_text())
    assert doc == {"version": "1.2.0", "chapters": [{"startTime": 0, "title": "Finding documents"},
                                                    {"startTime": 95.5, "title": "Scoring"},
                                                    {"startTime": 200, "title": "Wrap-up"}]}
    assert two.find(PODCAST + "chapters") is None
    assert not [f for f in _files(dest) if f.endswith(".chapters.json") and f != key]
    # the channel declares the namespace, also with no chapters at all
    raw = (dest / "feed.xml").read_text()
    assert f'xmlns:podcast="{feed_mod.PODCAST_NS}"' in raw
    assert b'xmlns:podcast="https://podcastindex.org/namespace/1.0"' in feed_mod.build_xml({}, "https://x", [], "c.png", {})
    # uploaded with the chapters content type
    put = [c for c in inject.calls if c[1] == "copyto" and c[3].endswith(".chapters.json")]
    assert len(put) == 1 and "Content-Type: application/json+chapters" in put[0]


def test_chapters_json_is_ascending_and_valid():
    doc = json.loads(feed_mod.chapters_json([(0.0, "A"), (12.25, "B")]))
    assert doc["version"] == "1.2.0"
    starts = [c["startTime"] for c in doc["chapters"]]
    assert starts == sorted(starts) == [0, 12.25]


def test_read_chapters_sorts_ascending_and_names_untitled(monkeypatch):
    out = json.dumps({"chapters": [{"start_time": "20.5", "tags": {"title": "B"}}, {"start_time": "0.000000"}]})
    monkeypatch.setattr(feed_mod.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, stdout=out, stderr=""))
    assert feed_mod.read_chapters(Path("x.mp3")) == [(0.0, "Chapter 1"), (20.5, "B")]


@needs_rclone
def test_chapters_follow_the_mp3_lifecycle(project, monkeypatch):
    dest = _local_remote(project)
    CHAPS[b"first"] = ABOUT
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    _publish(project)
    old = _chapters_key(_items(dest)["elasticsearch-01-find"])
    inject = Inject(monkeypatch)
    out = _publish(project, now=T0 + timedelta(minutes=1))     # unchanged: nothing uploaded, nothing pruned
    assert out["pruned"] == [] and not [c for c in inject.calls if c[1] == "copyto" and "episodes/" in c[3]]
    assert _chapters_key(_items(dest)["elasticsearch-01-find"]) == old

    CHAPS[b"second render"] = ABOUT[:2]
    put_audio(lesson, b"second render")
    _publish(project, now=T0 + timedelta(days=3))
    new = _chapters_key(_items(dest)["elasticsearch-01-find"])
    assert new != old and old in _files(dest) and old in _retired(dest)   # referenced by apps' old feed: grace
    _publish(project, now=T0 + timedelta(days=10))
    assert old not in _files(dest) and new in _files(dest)

    drop_audio(lesson)
    (lesson.notes).unlink()
    (lesson.script_path).unlink()
    _lesson(project, "02-score", "B", 2, b"b")
    _publish(project, now=T0 + timedelta(days=11), remove=True)
    assert new in _files(dest) and new in _retired(dest)                   # retired, kept for the grace period
    _publish(project, now=T0 + timedelta(days=19))
    assert new not in _files(dest)


@needs_rclone
def test_live_item_without_mp3_keeps_its_chapters_tag_and_object(project):
    dest = _local_remote(project)
    CHAPS[b"first"] = ABOUT
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    _publish(project)
    key = _chapters_key(_items(dest)["elasticsearch-01-find"])
    drop_audio(lesson)                                  # lesson stays, MP3 gone: the live item is carried over
    _publish(project, now=T0 + timedelta(days=30))
    assert _chapters_key(_items(dest)["elasticsearch-01-find"]) == key
    assert key in _files(dest) and key not in _retired(dest)


# ---------- landing page ----------

@needs_rclone
def test_landing_page_lists_the_feed_and_escapes_everything(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", r'Find <b>\"x\"</b> & more', 1, b"audio-one",
            "description: 'Say \"hi\" <script>alert(1)</script> & bye'\n")
    _lesson(project, "02-score", "Scoring", 2, b"audio-two")
    _publish(project)
    html = (dest / "index.html").read_text()
    assert html == page.render((dest / "feed.xml").read_bytes()).decode()  # rendered from the written feed
    ch = _live(dest).find("channel")
    assert '<meta name="robots" content="noindex">' in html and '<html lang="en">' in html
    assert '<p class="by">Me</p>' in html  # the author
    assert "<title>My &lt;Lessons&gt; &amp; more</title>" in html and "<h1>My &lt;Lessons&gt; &amp; more</h1>" in html
    assert ch.findtext("description") in html or ch.findtext("description").replace("&", "&amp;") in html
    assert f'<img src="{ch.find(ITUNES + "image").get("href")}"' in html
    feed_url = PREFIX + "feed.xml"
    bare = feed_url.removeprefix("https://")
    assert f'<a href="{feed_url}">{feed_url}</a>' in html
    assert f'href="pktc://subscribe/{bare}"' in html and f'href="podcast://{bare}"' in html
    assert 'href="overcast://x-callback-url/add?url=https%3A%2F%2Fpub-x.r2.dev%2Ffeed.xml"' in html
    # every text value is escaped, nothing active and nothing external
    assert "<script" not in html and "<b>" not in html and "alert(1)</script>" not in html
    assert "Find &lt;b&gt;&quot;x&quot;&lt;/b&gt; &amp; more" in html
    assert "Say &quot;hi&quot; &lt;script&gt;alert(1)&lt;/script&gt; &amp; bye" in html
    import re
    for url in re.findall(r'(?:href|src)="([^"]+)"', html):
        assert url.startswith((PREFIX, "pktc://", "podcast://", "overcast://")), url
    # every item, newest first, each with its player on the enclosure
    items = list(_live(dest).iter("item"))
    order = [i.findtext("title") for i in items]
    assert html.index(escape_title(order[0])) < html.index(escape_title(order[1]))
    for item in items:
        assert f'<audio controls preload="none" src="{item.find("enclosure").get("url")}"></audio>' in html
        assert item.findtext(ITUNES + "duration") in html
    assert "2026-01-01" in html


def escape_title(text: str) -> str:
    from html import escape
    return escape(text)


@needs_rclone
def test_landing_page_follows_the_feed_language_and_keeps_a_live_item_without_mp3(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    b = _lesson(project, "02-score", "B", 2, b"b")
    _publish(project)
    drop_audio(b)  # still a lesson: its live item stays, so the page keeps it too
    cfg = yaml.safe_load((project / "podcast.yaml").read_text())
    cfg["language"] = "German"
    publish_mod.publish(project, cfg, now=T0 + timedelta(days=1))
    html = (dest / "index.html").read_text()
    assert '<html lang="de">' in html and "Elasticsearch 2: B" in html and html.count("<audio ") == 2


@needs_rclone
def test_prune_keeps_the_page_and_a_prefix_moves_it(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _edit_config(project, prefix="sub")
    (dest / "sub").mkdir()
    _publish(project)
    assert (dest / "sub" / "index.html").is_file() and not (dest / "index.html").exists()
    _publish(project, now=T0 + timedelta(days=30))  # a second publish prunes; the page stays
    assert (dest / "sub" / "index.html").is_file()


@needs_rclone
def test_dry_run_reports_a_missing_page_but_does_not_diff_an_existing_one(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    assert _dry(project)["feed"] == []
    (dest / "index.html").write_text("edited by hand")  # exists: not diffed
    assert _dry(project)["feed"] == []
    (dest / "index.html").unlink()
    out = json.loads(runner.invoke(app, ["publish", "--dry-run", "--json"]).stdout)
    assert out["feed"] == ["index.html"] and not out["new"] and not out["changed"]
    _publish(project, now=T0 + timedelta(days=1))
    assert (dest / "index.html").is_file() and _dry(project)["feed"] == []


# ---------- WebSub: podcast apps are told of each publish ----------

REAL_NOTIFY_HUB = publish_mod.notify_hub  # taken at import, before the autouse stub replaces it


def test_feed_names_the_websub_hub():
    xml = feed_mod.build_xml({}, "https://pub.example.dev", [], "cover-x.png", {})
    links = ET.fromstring(xml).find("channel").findall(f"{{{feed_mod.ATOM}}}link")
    assert {"href": "https://pubsubhubbub.appspot.com/", "rel": "hub"} in [dict(l.attrib) for l in links]


def _as_s3(monkeypatch):
    """A local-folder target that publish treats as S3 (endpoint set); rclone ignores the endpoint for a path."""
    real = publish_mod.resolve_target

    def resolve(config, root):
        t = real(config, root)
        t.endpoint = "https://s3.example.dev"
        t.creds = {"S3_ACCESS_KEY_ID": "test-key", "S3_SECRET_ACCESS_KEY": "test-secret"}
        return t
    monkeypatch.setattr(publish_mod, "resolve_target", resolve)


@needs_rclone
def test_publish_to_s3_notifies_the_hub_after_feed_and_page(project, monkeypatch):
    _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"first")
    _as_s3(monkeypatch)
    inject = Inject(monkeypatch)
    pings = []

    def notify(url):
        pings.append(url)
        inject.calls.append(["hub", url])
        return "notified"
    monkeypatch.setattr(publish_mod, "notify_hub", notify)
    out = _publish(project)
    assert pings == [out["feed_url"]] and out["feed_url"].endswith("/feed.xml") and out["hub"] == "notified"
    names = [c[0] if c[0] == "hub" else Path(c[3]).name if c[1] == "copyto" else c[1] for c in inject.calls]
    assert names.index("hub") > names.index("index.html") > max(i for i, n in enumerate(names) if n == "feed.xml")


@needs_rclone
def test_a_failed_hub_notification_does_not_fail_the_publish(project, monkeypatch):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"first")
    _as_s3(monkeypatch)
    monkeypatch.setattr(publish_mod, "notify_hub", lambda url: "failed: hub answered HTTP 503")
    monkeypatch.chdir(project)
    result = CliRunner().invoke(app, ["publish", "--json"])
    assert result.exit_code == 0, result.output
    assert json.loads(result.output)["hub"] == "failed: hub answered HTTP 503"
    assert _complete(dest)
    result = CliRunner().invoke(app, ["publish"])
    assert result.exit_code == 0 and "warning: podcast apps were not notified" in result.output


@needs_rclone
def test_publish_into_a_local_folder_never_notifies_the_hub(project):
    _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"first")
    assert _publish(project)["hub"] == "skipped"  # the autouse stub raises if the hub is notified


class _Resp:
    def __init__(self, status):
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


@pytest.mark.parametrize("answer, expected", [
    (_Resp(204), "notified"),
    (urllib.error.HTTPError("u", 503, "busy", {}, None), "failed: hub answered HTTP 503"),
    (urllib.error.URLError("no route"), "failed: <urlopen error no route>"),
])
def test_notify_hub_posts_the_feed_url_and_reports_the_outcome(monkeypatch, answer, expected):
    sent = []

    def urlopen(req, timeout):
        sent.append((req.full_url, req.get_method(), parse_qs(req.data.decode()), timeout))
        if isinstance(answer, Exception):
            raise answer
        return answer
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)
    assert REAL_NOTIFY_HUB("https://pub.example.dev/feed.xml") == expected
    assert sent == [("https://pubsubhubbub.appspot.com/", "POST",
                     {"hub.mode": ["publish"], "hub.url": ["https://pub.example.dev/feed.xml"]}, 10)]
