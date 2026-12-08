"""Model-based test of publish and the feed under arbitrary action sequences (render stays in example tests).

A fake project in a temp dir, ffmpeg-made MP3s placed the way render leaves them, a local folder as the bucket
prefix (real rclone), no network. The oracle is the live feed.xml itself: what it lists must exist, dates never
change, nothing is removed without --remove, objects outlive their last reference by 7 days, and a successful
publish leaves nothing unpublished. Default is a quick run; PODCAST_SOAK=1 runs a long soak
(PODCAST_SOAK_EXAMPLES / PODCAST_SOAK_STEPS tune it).
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

import pytest
import yaml
from hypothesis import HealthCheck, Phase, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule
from typer.testing import CliRunner

from podcasts import feed as feed_mod
from podcasts import page
from podcasts import publish as publish_mod
from podcasts.cli import app
from audio_helpers import put_audio
from podcasts.project import Lesson

pytestmark = pytest.mark.skipif(not (shutil.which("rclone") and shutil.which("ffmpeg") and shutil.which("ffprobe")),
                                reason="rclone, ffmpeg and ffprobe are needed")

PREFIX = "https://pub-x.r2.dev/"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
PUBNS = "{" + feed_mod.PUB_NS + "}"
GRACE = timedelta(days=7)
SOAK = os.environ.get("PODCAST_SOAK") == "1"
EXAMPLES = int(os.environ.get("PODCAST_SOAK_EXAMPLES", "200")) if SOAK else 12
STEPS = int(os.environ.get("PODCAST_SOAK_STEPS", "40")) if SOAK else 14

# (rclone operation, substring of its target, which matching call): each is one publish step
FAILURES = [("lsjson", "", 0), ("cat", "", 0), ("copyto", "episodes/", 0), ("copyto", "cover-", 0),
            ("copyto", "feed.xml", 0), ("copyto", "feed.xml", 1), ("copyto", "index.html", 0), ("deletefile", "", 0)]

_BASE: list[bytes] = []


def fake_mp3(render_id: int) -> bytes:
    """One real MP3 made once with ffmpeg; padding bytes after it make every render id a different file."""
    if not _BASE:
        _BASE.append(subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-q:a", "9",
                                     "-f", "mp3", "-"], capture_output=True, check=True).stdout)
    return _BASE[0] + b"\0" * render_id


def _make_project(root: Path) -> None:
    (root / "voices").mkdir()
    (root / "voices" / "v1.wav").write_bytes(b"wav")
    (root / "voices" / "v1.txt").write_text("Ref.\n")
    cfg = yaml.safe_load((Path(__file__).parents[1] / "podcast.yaml").read_text())
    cfg.pop("pronunciations", None)
    cfg["voice"] = "v1"
    cfg["publish"] = {"title": "Lessons", "author": "Me"}
    (root / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    (root / ".env").write_text(f"PUBLIC_URL={PREFIX}\nPODCAST_PUBLISH_DIR={root.parent / 'bucket'}\n")


def test_probe_duration_on_a_real_mp3(tmp_path):
    mp3 = tmp_path / "a.mp3"
    mp3.write_bytes(fake_mp3(0))
    assert 0.8 < feed_mod.probe_duration(mp3) < 1.3  # real ffprobe, no stub
    mp3.write_bytes(b"not an mp3 at all")
    with pytest.raises(feed_mod.FeedError, match="ffprobe"):
        feed_mod.probe_duration(mp3)


def test_read_chapters_on_a_real_mp3_with_id3_chapters(tmp_path):
    meta = tmp_path / "meta.txt"
    meta.write_text(";FFMETADATA1\n[CHAPTER]\nTIMEBASE=1/1000\nSTART=0\nEND=400\ntitle=One\n"
                    "[CHAPTER]\nTIMEBASE=1/1000\nSTART=400\nEND=1000\ntitle=Two\n")
    mp3 = tmp_path / "c.mp3"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", "-i", str(meta),
                    "-map_metadata", "1", "-map_chapters", "1", "-id3v2_version", "3", str(mp3)], check=True)
    assert feed_mod.read_chapters(mp3) == [(0.0, "One"), (0.4, "Two")]
    plain = tmp_path / "p.mp3"
    plain.write_bytes(fake_mp3(0))
    assert feed_mod.read_chapters(plain) == []


class PublishMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.tmp = Path(tempfile.mkdtemp(prefix="podcast-stateful-")).resolve()
        self.root = self.tmp / "project"
        self.root.mkdir()
        self.bucket = self.tmp / "bucket"
        self.bucket.mkdir()
        _make_project(self.root)
        self.cwd = os.getcwd()
        os.chdir(self.root)
        self.env = {k: os.environ.get(k) for k in ("PODCAST_PUBLISH_LOCK_DIR",)}
        os.environ["PODCAST_PUBLISH_LOCK_DIR"] = str(self.tmp / "locks")
        self.runner = CliRunner()
        self.real_probe = feed_mod.probe_duration
        feed_mod.probe_duration = lambda path: 1.0  # real ffprobe runs in the dedicated test
        self.clock = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.real_publish = publish_mod.publish
        # every publish happens an hour later, so a re-dated episode shows up as a changed pubDate
        publish_mod.publish = lambda root, cfg, now=None, remove=False: self.real_publish(
            root, cfg, now=self._tick(), remove=remove)
        self.lessons: dict[str, dict] = {}   # slug -> {id, series, episode, desc, title, script, rid, file}
        self.counter = 0
        self.render_ids = 0
        self.dates: dict[str, str] = {}      # guid -> pubDate seen in the live feed
        self.unreferenced: dict[str, datetime] = {}  # object key -> when the model saw it leave the live feed
        self.last_refs: set[str] = set()
        self.saved_feed: bytes | None = None
        self.clean = False                   # a successful publish happened and nothing changed since

    def _tick(self) -> datetime:
        self.clock += timedelta(hours=1)
        return self.clock

    def teardown(self):
        publish_mod.publish = self.real_publish
        feed_mod.probe_duration = self.real_probe
        for k, v in self.env.items():
            os.environ.pop(k, None) if v is None else os.environ.__setitem__(k, v)
        os.chdir(self.cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers -------------------------------------------------------------------------------------
    def _notes(self, slug: str) -> Path:
        m = self.lessons[slug]
        return self.root / "lessons" / m["series"].lower() / f"{m['file']}.md"

    def _write(self, slug: str) -> Lesson:
        m = self.lessons[slug]
        notes = self._notes(slug)
        notes.parent.mkdir(parents=True, exist_ok=True)
        desc = f"description: {json.dumps(m['desc'])}\n" if m["desc"] else ""
        notes.write_text(f'---\nid: {m["id"]}\ntitle: {json.dumps(m["title"])}\nseries: {m["series"]}\n'
                         f'episode: {m["episode"]}\n{desc}---\n\nNotes & <more>.\n')
        notes.with_name(f"{m['file']}.script.md").write_text(f"## Part\n\nSpeech {m['script']}.\n")
        return Lesson.load(notes)

    def _render(self, slug: str) -> None:
        self.render_ids += 1
        put_audio(Lesson.load(self._notes(slug)), fake_mp3(self.render_ids))
        self.lessons[slug]["rid"] = self.render_ids

    def _run(self, *args: str):
        res = self.runner.invoke(app, list(args))
        assert res.exception is None or isinstance(res.exception, SystemExit), f"traceback: {res.exception!r}\n{res.output}"
        assert "Traceback" not in res.output
        return res

    def _live(self) -> ET.Element | None:
        path = self.bucket / "feed.xml"
        return ET.parse(path).getroot() if path.exists() else None

    def _live_guids(self) -> set[str]:
        root = self._live()
        return {i.findtext("guid") for i in root.iter("item")} if root is not None else set()

    def _files(self) -> set[str]:
        return {p.relative_to(self.bucket).as_posix() for p in self.bucket.rglob("*") if p.is_file()}

    def _refs(self, root: ET.Element) -> set[str]:
        urls = [e.get("url") for e in root.iter("enclosure")] + [root.find("channel/" + ITUNES + "image").get("href")]
        return {unquote(u.removeprefix(PREFIX)) for u in urls}

    def _changed(self) -> None:
        self.clean = False

    # ---- rules: the project --------------------------------------------------------------------------
    @rule(series=st.sampled_from(["Elasticsearch", "Kafka"]), desc=st.sampled_from(["", "A tour & <overview>.", "ünï"]),
          render=st.booleans())
    def add_lesson(self, series, desc, render):
        self.counter += 1
        slug = f"{self.counter:02d}-lesson"
        self.lessons[slug] = {"id": f"{series.lower()}-{slug}", "series": series, "episode": self.counter,
                              "desc": desc, "title": f"Lesson {slug}", "script": 0, "rid": None, "file": slug}
        self._write(slug)
        if render:
            self._render(slug)
        self._changed()

    @precondition(lambda self: self.lessons)
    @rule(data=st.data(), title=st.sampled_from(["Renamed", "Ünïcode & <title>", "Another"]))
    def rename_lesson(self, data, title):
        """New title and a new notes file name: the id, so the feed GUID, stays."""
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        old = self._notes(slug)
        old_script = old.with_name(f"{self.lessons[slug]['file']}.script.md")
        self.lessons[slug]["title"] = title
        self.lessons[slug]["file"] += "-r"
        new = self._notes(slug)
        old.rename(new)
        old_script.rename(new.with_name(f"{self.lessons[slug]['file']}.script.md"))
        self._write(slug)
        self._changed()

    @precondition(lambda self: self.lessons)
    @rule(data=st.data())
    def edit_script(self, data):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        self.lessons[slug]["script"] += 1
        self._write(slug)
        self._changed()

    @precondition(lambda self: self.lessons)
    @rule(data=st.data(), desc=st.sampled_from(["", "New description", "Tom & Jerry <b>"]))
    def edit_description(self, data, desc):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        self.lessons[slug]["desc"] = desc
        self._write(slug)
        self._changed()

    @precondition(lambda self: self.lessons)
    @rule(data=st.data())
    def render_one(self, data):
        self._render(data.draw(st.sampled_from(sorted(self.lessons))))
        self._changed()

    @precondition(lambda self: self.lessons)
    @rule(data=st.data())
    def delete_lesson(self, data):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        path = self._notes(slug)
        path.unlink()
        path.with_name(f"{self.lessons[slug]['file']}.script.md").unlink()  # the MP3 stays behind, orphaned
        del self.lessons[slug]
        self._changed()

    @rule()
    def delete_episodes_dir(self):
        shutil.rmtree(self.root / "episodes", ignore_errors=True)
        for m in self.lessons.values():
            m["rid"] = None
        self._changed()

    @rule(days=st.sampled_from([0, 1, 3, 6, 7, 8, 20]))
    def advance_clock(self, days):
        self.clock += timedelta(days=days, minutes=1)
        self._changed()

    # ---- rules: publishing ---------------------------------------------------------------------------
    @rule()
    def publish(self):
        """The user's publish: a refusal for lessons that are gone is answered with --remove."""
        before = self._live_guids()
        gone = before - {m["id"] for m in self.lessons.values()}
        res = self._run("publish", "--json")
        if gone:
            assert res.exit_code == 1 and "--remove" in json.loads(res.stdout)["error"], res.output
            assert self._live_guids() == before  # a refusal changes nothing
            res = self._run("publish", "--remove", "--json")
        assert res.exit_code == 0, res.output
        assert json.loads(res.stdout)["published"] is True
        expected = {m["id"] for m in self.lessons.values() if m["rid"] is not None} | (before - gone)
        assert self._live_guids() == expected
        self._after_success()

    def _after_success(self):
        self.clean = True
        root = self._live()
        refs = self._refs(root)
        retired = {e.get("key") for e in root.iter(PUBNS + "retired")}
        # leftovers are repaired: only the feed, what it references and young retired objects remain
        want = refs | retired | {"feed.xml", "index.html"}
        assert self._files() == want, self._files() ^ want
        # the landing page is rendered from the feed that is live
        assert (self.bucket / "index.html").read_bytes() == page.render((self.bucket / "feed.xml").read_bytes())
        assert retired.isdisjoint(refs)

    @rule(series=st.sampled_from(["Elasticsearch", "Kafka"]))
    def publish_a_lesson_then_publish_again(self, series):
        """A published feed gains an episode and an existing one is re-rendered: dates of the old one stay."""
        self.add_lesson(series, "", True)
        self.publish()
        self.add_lesson(series, "", True)
        if self.lessons:
            self._render(sorted(self.lessons)[0])
        self.publish()

    @rule(failure=st.sampled_from(FAILURES), series=st.sampled_from(["Elasticsearch", "Kafka"]))
    def new_episode_publish_fails_then_retry(self, failure, series):
        """A published feed gains an episode and the next publish dies part-way: the retry repairs it."""
        self.add_lesson(series, "", True)
        self.publish()
        self.add_lesson(series, "", True)
        self.publish_fails_then_retry(failure)

    @rule(series=st.sampled_from(["Elasticsearch", "Kafka"]))
    def new_episode_upload_dies_before_the_feed(self, series):
        """The audio upload of a new episode dies: the live feed must not name audio that is not there."""
        self.add_lesson(series, "", True)
        self.publish()
        self.add_lesson(series, "", True)
        self.publish_fails_then_retry(("copyto", "episodes/", 0))

    @rule(failure=st.sampled_from(FAILURES))
    def publish_fails_then_retry(self, failure):
        """A publish dies at one rclone step (the step never runs); the user runs it again."""
        op, target, nth = failure
        real = subprocess.run
        seen = []

        def wrapped(cmd, **kw):
            if cmd[0] == "rclone" and cmd[1] == op and target in (cmd[3] if op == "copyto" else cmd[-1]):
                seen.append(cmd)
                if len(seen) == nth + 1:
                    return subprocess.CompletedProcess(cmd, 1, "", "injected failure")
            return real(cmd, **kw)

        before = self._live_guids()
        gone = before - {m["id"] for m in self.lessons.values()}
        subprocess.run = wrapped
        try:
            res = self._run("publish", "--json", *(["--remove"] if gone else []))
        finally:
            subprocess.run = real
        if len(seen) > nth:
            assert res.exit_code == 1 and "injected failure" in json.loads(res.stdout)["error"], res.output
        else:  # that step never came up (nothing to upload or delete): the publish simply succeeded
            assert res.exit_code == 0, res.output
        self.clean = False
        self.live_feed_is_complete_and_dates_are_stable()  # the invariants also hold between failure and retry
        self.objects_outlive_their_last_reference_by_seven_days()
        self.publish()

    @rule()
    def delete_remote_feed(self):
        """The live feed.xml is lost: publish refuses while episode objects remain; restoring it repairs."""
        if not (self.bucket / "feed.xml").exists():
            return
        self.saved_feed = (self.bucket / "feed.xml").read_bytes()
        (self.bucket / "feed.xml").unlink()
        self.clean = False
        episode_objects = any(f.startswith("episodes/") for f in self._files())
        if episode_objects:
            res = self._run("publish", "--remove", "--json")
            assert res.exit_code == 1 and "feed lost" in json.loads(res.stdout)["error"], res.output
            assert "feed.xml" not in self._files()
            (self.bucket / "feed.xml").write_bytes(self.saved_feed)
        else:  # nothing under the prefix: the next publish is a first publish and dates start over
            self.dates.clear()
            self.last_refs = set()
            self.unreferenced.clear()
            (self.bucket / "feed.xml").write_bytes(self.saved_feed)
        self._observe()

    # ---- invariants ----------------------------------------------------------------------------------
    def _observe(self) -> None:
        """Track what the live feed references, for the grace-period invariant."""
        root = self._live()
        refs = self._refs(root) if root is not None else set()
        for key in self.last_refs - refs:
            self.unreferenced.setdefault(key, self.clock)
        for key in refs:
            self.unreferenced.pop(key, None)
        self.last_refs = refs

    @invariant()
    def live_feed_is_complete_and_dates_are_stable(self):
        self._observe()
        root = self._live()
        assert not (self.root / "site").exists() and not (self.bucket / ".published.json").exists()
        if root is None:
            return
        assert root.tag == "rss" and root.get("version") == "2.0"
        channel = root.find("channel")
        assert channel.findtext(ITUNES + "author") and channel.find(ITUNES + "image") is not None
        files = self._files()
        seen = {}
        for item in channel.findall("item"):
            guid = item.findtext("guid")
            assert guid not in seen, f"duplicate guid {guid}"
            seen[guid] = item.findtext("pubDate")
            enc = item.find("enclosure")
            rel = unquote(enc.get("url").removeprefix(PREFIX))
            assert rel in files, f"enclosure {enc.get('url')} does not resolve"
            assert (self.bucket / rel).stat().st_size == int(enc.get("length"))
        assert self._refs(root) <= files, "the cover does not resolve"
        for guid, date in seen.items():
            assert self.dates.setdefault(guid, date) == date, f"pubDate of {guid} changed"
        for guid in set(self.dates) - set(seen):
            del self.dates[guid]

    @invariant()
    def objects_outlive_their_last_reference_by_seven_days(self):
        files = self._files()
        for key, since in self.unreferenced.items():
            if self.clock - since < GRACE:
                assert key in files, f"{key} was deleted {self.clock - since} after it left the feed"

    @invariant()
    def no_unpublished_changes_after_a_successful_publish(self):
        if not self.clean or self._live() is None:
            return
        out = publish_mod.dry_run(self.root, yaml.safe_load((self.root / "podcast.yaml").read_text()))
        assert out == {"published": True, "new": [], "changed": [], "removed": [], "feed": []}, out


PHASES = [p for p in Phase if p is not Phase.shrink] if os.environ.get("PODCAST_NO_SHRINK") else list(Phase)
PublishMachine.TestCase.settings = settings(
    max_examples=EXAMPLES, stateful_step_count=STEPS, deadline=None, derandomize=not SOAK,
    suppress_health_check=list(HealthCheck), database=None, phases=PHASES)
TestPublishMachine = PublishMachine.TestCase
