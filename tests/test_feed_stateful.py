"""Model-based test of render -> feed -> publish under arbitrary action sequences.

A fake project in a temp dir, ffmpeg-made MP3s written the way render.py leaves them (MP3 plus the
rendered.hash stamp), a local folder as the rclone destination (real rclone), real ffprobe, no network.
Default is a quick run; PODCAST_SOAK=1 runs a long soak (PODCAST_SOAK_EXAMPLES / PODCAST_SOAK_STEPS tune it).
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
from hypothesis import HealthCheck, settings, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule
from typer.testing import CliRunner

from podcasts import feed as feed_mod
from podcasts.cli import app
from podcasts.project import Lesson, lesson_status, render_hash

pytestmark = pytest.mark.skipif(not (shutil.which("rclone") and shutil.which("ffmpeg") and shutil.which("ffprobe")),
                                reason="rclone, ffmpeg and ffprobe are needed")

PREFIX = "https://pub-x.r2.dev/"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
SPECIAL = {"feed.xml", ".published.json"}
SOAK = os.environ.get("PODCAST_SOAK") == "1"
EXAMPLES = int(os.environ.get("PODCAST_SOAK_EXAMPLES", "200")) if SOAK else 12
STEPS = int(os.environ.get("PODCAST_SOAK_STEPS", "40")) if SOAK else 12

STEPS_FAILING = ["audio", "feed", "manifest", "delete"]


def rclone_step(cmd: list[str]) -> str:
    """Which publish step an rclone command is: audio, feed, manifest, delete (or fetch)."""
    if cmd[1] == "copy":
        return "audio"
    if cmd[1] == "delete":
        return "delete"
    return "feed" if cmd[2].endswith("site/feed.xml") else "manifest" if cmd[2].endswith(".new") else "fetch"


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
    cfg["publish"] = {"remote": str(root.parent / "bucket"), "base_url": PREFIX, "title": "Lessons", "author": "Me"}
    (root / "podcast.yaml").write_text(yaml.safe_dump(cfg))


def test_probe_duration_on_a_real_mp3(tmp_path):
    mp3 = tmp_path / "a.mp3"
    mp3.write_bytes(fake_mp3(0))
    assert 0.8 < feed_mod.probe_duration(mp3) < 1.3  # real ffprobe, no stub
    mp3.write_bytes(b"not an mp3 at all")
    with pytest.raises(feed_mod.FeedError, match="ffprobe"):
        feed_mod.probe_duration(mp3)


class PublishMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.tmp = Path(tempfile.mkdtemp(prefix="podcast-stateful-")).resolve()
        self.root = self.tmp / "project"
        self.root.mkdir()
        self.bucket = self.tmp / "bucket"
        self.bucket.mkdir()
        (self.bucket / "notes.txt").write_text("foreign file, not ours")
        (self.bucket / "other").mkdir()
        (self.bucket / "other" / "keep.bin").write_bytes(b"foreign too")
        self.foreign = {"notes.txt", "other/keep.bin"}
        _make_project(self.root)
        self.cwd = os.getcwd()
        os.chdir(self.root)
        self.runner = CliRunner()
        self.real_probe = feed_mod.probe_duration
        feed_mod.probe_duration = lambda path: 1.0  # real ffprobe runs in the dedicated test
        self.clock = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.real_publish, self.real_build = feed_mod.publish_site, feed_mod.build_site
        # every publish or preview happens a day later, so a re-dated episode shows up as a changed pubDate
        feed_mod.publish_site = lambda root, cfg, now=None: self.real_publish(root, cfg, now=self._tick())
        feed_mod.build_site = lambda root, cfg, now=None: self.real_build(root, cfg, now=self._tick())
        self.lessons: dict[str, dict] = {}   # slug -> {series, episode, desc, body, script, rid}
        self.counter = 0
        self.render_ids = 0
        self.audio = 0
        self.remote_guids: set[str] = set()  # what the remote feed must list
        self.dates: dict[str, str] = {}      # guid -> pubDate seen in the remote feed
        self.cache: dict[str, int] | None = None  # site/ manifest cache: guid -> render id, None if absent
        self.leaked: set[str] = set()        # remote files a failed publish or a lost manifest left unpruned
        self.published_once = False

    def _tick(self) -> datetime:
        self.clock += timedelta(days=1)
        return self.clock

    def teardown(self):
        feed_mod.publish_site, feed_mod.build_site = self.real_publish, self.real_build
        feed_mod.probe_duration = self.real_probe
        os.chdir(self.cwd)
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- helpers -------------------------------------------------------------------------------------
    def _path(self, slug: str) -> Path:
        return self.root / "lessons" / self.lessons[slug]["series"].lower() / f"{slug}.md"

    def _write(self, slug: str) -> Lesson:
        m = self.lessons[slug]
        notes = self._path(slug)
        notes.parent.mkdir(parents=True, exist_ok=True)
        desc = f"description: {json.dumps(m['desc'])}\n" if m["desc"] else ""
        notes.write_text(f'---\ntitle: "Lesson {slug}"\nseries: {m["series"]}\nepisode: {m["episode"]}\n{desc}---\n\n'
                         f'Notes {m["body"]} & <more>.\n')
        notes.with_name(f"{slug}.script.md").write_text(f"## Part\n\nSpeech {m['script']}.\n")
        return Lesson.load(notes)

    def _render(self, slug: str) -> None:
        lesson = Lesson.load(self._path(slug))
        self.render_ids += 1
        lesson.out_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = lesson.out_path.with_suffix(".tmp")
        tmp.write_bytes(fake_mp3(self.render_ids))
        tmp.replace(lesson.out_path)
        lesson.build_dir.mkdir(parents=True, exist_ok=True)
        (lesson.build_dir / "rendered.hash").write_text(render_hash(lesson))
        self.lessons[slug]["rid"] = self.render_ids

    def _guid(self, slug: str) -> str:
        return f"{self.lessons[slug]['series'].lower()}/{slug}"

    def _current(self) -> dict[str, int]:
        return {self._guid(s): m["rid"] for s, m in self.lessons.items() if m["rid"] is not None}

    def _run(self, *args: str):
        res = self.runner.invoke(app, list(args))
        assert res.exception is None or isinstance(res.exception, SystemExit), f"traceback: {res.exception!r}\n{res.output}"
        assert "Traceback" not in res.output
        return res

    def _remote_feed(self) -> ET.Element | None:
        path = self.bucket / "feed.xml"
        return ET.parse(path).getroot() if path.exists() else None

    def _remote_files(self) -> set[str]:
        return {p.relative_to(self.bucket).as_posix() for p in self.bucket.rglob("*") if p.is_file()}

    def _remote_manifest_files(self) -> set[str]:
        path = self.bucket / ".published.json"
        return feed_mod.parse_manifest(path.read_text(), str(path)).files() if path.exists() else set()

    # ---- rules ---------------------------------------------------------------------------------------
    @rule(series=st.sampled_from(["Elasticsearch", "Kafka"]), desc=st.sampled_from(["", "A tour & <overview>.", "ünï"]))
    def add_lesson(self, series, desc):
        self.counter += 1
        slug = f"{self.counter:02d}-lesson"
        self.lessons[slug] = {"series": series, "episode": self.counter, "desc": desc, "body": 0, "script": 0, "rid": None}
        self._write(slug)

    @rule(series=st.sampled_from(["Elasticsearch", "Kafka"]))
    def add_rendered_lesson(self, series):
        """A lesson written and rendered in one go (reaches publishable states in fewer steps)."""
        self.add_lesson(series, "")
        self._render(f"{self.counter:02d}-lesson")

    @precondition(lambda self: self.lessons)
    @rule(data=st.data())
    def edit_notes_body(self, data):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        self.lessons[slug]["body"] += 1
        self._write(slug)

    @precondition(lambda self: self.lessons)
    @rule(data=st.data())
    def edit_script(self, data):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        self.lessons[slug]["script"] += 1
        self._write(slug)

    @precondition(lambda self: self.lessons)
    @rule(data=st.data(), desc=st.sampled_from(["", "New description", "Tom & Jerry <b>"]))
    def edit_description(self, data, desc):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        before = lesson_status(Lesson.load(self._path(slug)))["state"]
        self.lessons[slug]["desc"] = desc
        self._write(slug)
        assert lesson_status(Lesson.load(self._path(slug)))["state"] == before  # feed-only edit changes no state

    @rule()
    def change_audio_setting(self):
        self.audio += 1
        cfg = yaml.safe_load((self.root / "podcast.yaml").read_text())
        cfg["audio"] = {**(cfg.get("audio") or {}), "artist": f"Artist {self.audio}"}
        (self.root / "podcast.yaml").write_text(yaml.safe_dump(cfg))

    @precondition(lambda self: self.lessons)
    @rule(data=st.data())
    def render_one(self, data):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        self._render(slug)
        assert lesson_status(Lesson.load(self._path(slug)))["state"] == "done"

    @rule()
    def render_all_outdated(self):
        for slug in sorted(self.lessons):
            if lesson_status(Lesson.load(self._path(slug)))["state"] in ("needs-audio", "audio-outdated"):
                self._render(slug)
        assert all(lesson_status(Lesson.load(self._path(s)))["state"] == "done" for s in self.lessons)

    @precondition(lambda self: self.lessons)
    @rule(data=st.data())
    def delete_lesson(self, data):
        slug = data.draw(st.sampled_from(sorted(self.lessons)))
        path = self._path(slug)
        path.unlink()
        path.with_name(f"{slug}.script.md").unlink()  # the rendered MP3 stays behind, orphaned
        del self.lessons[slug]

    @rule()
    def delete_site(self):
        shutil.rmtree(self.root / "site", ignore_errors=True)
        self.cache = None

    @rule(name=st.sampled_from([".DS_Store", "cover.tmp", "junk.txt", "episodes/stray.mp3", "episodes/x/y.txt"]))
    def stray_site_file(self, name):
        path = self.root / "site" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("stray")

    @rule()
    def feed_preview(self):
        res = self._run("feed", "--json")
        assert res.exit_code == 0, res.output

    @rule()
    def lose_remote_manifest(self):
        """The bucket manifest disappears: the next publish seeds from the live feed and prunes nothing."""
        if (self.bucket / ".published.json").exists():
            self.leaked |= self._remote_manifest_files()
            (self.bucket / ".published.json").unlink()

    @rule()
    def publish(self):
        res = self._run("publish", "--json")
        assert res.exit_code == 0, res.output
        out = json.loads(res.stdout)
        assert out["published"] is True
        self._published()

    @rule(step=st.sampled_from(STEPS_FAILING))
    def publish_fails_then_retry(self, step):
        """The user's usual reaction to a failed publish: run it again (the invariants run in between)."""
        self.publish_fails_at(step)
        self.remote_feed_is_valid_and_resolves()
        self.publish()

    @rule(series=st.sampled_from(["Elasticsearch", "Kafka"]))
    def new_episode_publish_dies_after_feed_then_retry(self, series):
        """A published feed gains an episode, feed.xml goes out, the manifest upload fails: the retry keeps its date."""
        self.publish()
        self.add_rendered_lesson(series)
        self.publish_fails_then_retry("manifest")

    @rule(step=st.sampled_from(STEPS_FAILING), series=st.sampled_from(["Elasticsearch", "Kafka"]))
    def new_episode_publish_fails_then_retry(self, step, series):
        """A published feed gains an episode and the publish dies part-way: the retry must keep what went live."""
        self.publish()
        self.add_rendered_lesson(series)
        self.publish_fails_then_retry(step)

    @rule(step=st.sampled_from(STEPS_FAILING))
    def publish_fails_at(self, step):
        """The named rclone step does not run at all and reports failure; the earlier steps did run."""
        injected = []
        real = subprocess.run

        def wrapped(cmd, **kw):
            if cmd[:1] == ["rclone"] and rclone_step(cmd) == step:
                injected.append(step)
                return subprocess.CompletedProcess(cmd, 1, "", "injected failure")
            return real(cmd, **kw)

        feed_mod.subprocess.run = wrapped
        try:
            res = self._run("publish", "--json")
        finally:
            feed_mod.subprocess.run = real
        if not injected:  # e.g. nothing to prune: the step never came up and the publish succeeded
            assert res.exit_code == 0, res.output
            self._published()
            return
        assert res.exit_code == 1 and "injected failure" in json.loads(res.stdout)["error"], res.output
        if step in ("manifest", "delete"):  # feed.xml (and for delete the manifest and its cache) went out
            self.remote_guids = set(self._current())
            self.published_once = True
        if step == "delete":
            self.cache = self._current()
        # files the failed publish uploaded or could not prune are allowed to stay unlisted until a manifest lists them
        self.leaked |= self._remote_files() - self._remote_manifest_files() - SPECIAL - self.foreign

    def _published(self):
        self.remote_guids = set(self._current())
        self.cache = self._current()
        self.published_once = True

    # ---- invariants ----------------------------------------------------------------------------------
    @invariant()
    def remote_feed_is_valid_and_resolves(self):
        root = self._remote_feed()
        if root is None:
            assert not self.published_once and not self.remote_guids
            return
        assert root.tag == "rss" and root.get("version") == "2.0"
        channel = root.find("channel")
        assert channel.findtext(ITUNES + "author") and channel.find(ITUNES + "image") is not None
        files = self._remote_files()
        seen = {}
        for item in channel.findall("item"):
            guid = item.findtext("guid")
            assert guid not in seen, f"duplicate guid {guid}"
            seen[guid] = item.findtext("pubDate")
            enc = item.find("enclosure")
            rel = unquote(enc.get("url").removeprefix(PREFIX))
            assert rel in files, f"enclosure {enc.get('url')} does not resolve"
            assert (self.bucket / rel).stat().st_size == int(enc.get("length"))
        # an episode leaves the feed only through a successful publish after its lesson was deleted
        assert set(seen) == self.remote_guids
        # GUID and pubDate never change once published
        for guid, date in seen.items():
            assert self.dates.setdefault(guid, date) == date, f"pubDate of {guid} changed"
        for guid in set(self.dates) - set(seen):
            del self.dates[guid]

    @invariant()
    def remote_files_match_manifest(self):
        files = self._remote_files()
        assert self.foreign <= files, "publish touched a file it never uploaded"
        if not (self.bucket / ".published.json").exists():
            return
        listed = self._remote_manifest_files()
        assert listed | SPECIAL <= files
        # a leak is excused only while the file is unlisted and still there; once a manifest lists it, it is accounted for
        self.leaked = (self.leaked & files) - listed
        extra = files - listed - SPECIAL - self.foreign
        assert extra <= self.leaked, f"unexpected remote files {extra - self.leaked}"

    @invariant()
    def dry_run_reports_unpublished_changes(self):
        res = self._run("publish", "--dry-run", "--json")
        assert res.exit_code == 0, res.output
        out = json.loads(res.stdout)
        cur, known = self._current(), self.cache
        guids = lambda key: sorted(e["guid"] for e in out[key])  # noqa: E731
        if known is None:
            assert out["published"] is False and guids("new") == sorted(cur) and not out["changed"] and not out["removed"]
        else:
            assert out["published"] is True
            assert guids("new") == sorted(set(cur) - set(known))
            assert guids("changed") == sorted(g for g in cur if g in known and known[g] != cur[g])
            assert guids("removed") == sorted(set(known) - set(cur))


PublishMachine.TestCase.settings = settings(
    max_examples=EXAMPLES, stateful_step_count=STEPS, deadline=None, derandomize=not SOAK,
    suppress_health_check=list(HealthCheck), database=None)
TestPublishMachine = PublishMachine.TestCase
