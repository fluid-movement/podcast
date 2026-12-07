"""Feed building and publishing: contents, stable GUID/pubDate, upload order. No network."""

from __future__ import annotations

import json
import shutil
import subprocess
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import unquote

import pytest
import yaml
from typer.testing import CliRunner

from podcasts import feed as feed_mod
from podcasts.cli import app
from podcasts.project import Lesson, check_lesson, render_hash

runner = CliRunner()
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
T0 = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
PREFIX = "https://pub-x.r2.dev/"


def _lesson(root: Path, slug: str, title: str, episode: int, audio: bytes, extra: str = "") -> Lesson:
    d = root / "lessons" / "es"
    d.mkdir(parents=True, exist_ok=True)
    notes = d / f"{slug}.md"
    notes.write_text(f'---\ntitle: "{title}"\nseries: Elasticsearch\nepisode: {episode}\n{extra}---\n\nNotes & <more>.\n')
    (d / f"{slug}.script.md").write_text("## Finding documents\n\nHello there.\n\n## Scoring\n\nMore speech.\n")
    lesson = Lesson.load(notes)
    lesson.out_path.parent.mkdir(parents=True, exist_ok=True)
    lesson.out_path.write_bytes(audio)
    lesson.build_dir.mkdir(parents=True, exist_ok=True)
    (lesson.build_dir / "rendered.hash").write_text(render_hash(lesson))
    return lesson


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
    cfg["publish"] = {"remote": "r2:lessons", "base_url": PREFIX, "title": "My <Lessons> & more", "author": "Me"}
    (tmp_path / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(feed_mod, "probe_duration", lambda p: 754.4)
    return tmp_path


def _build(root: Path, now=T0) -> dict:
    cfg = yaml.safe_load((root / "podcast.yaml").read_text())
    return feed_mod.build_site(root, cfg, now=now)


def _items(root: Path) -> dict[str, ET.Element]:
    tree = ET.parse(root / "site" / "feed.xml")
    return {i.findtext("guid"): i for i in tree.getroot().iter("item")}


def test_feed_contents(project):
    _lesson(project, "01-find", "How Elasticsearch finds your documents", 1, b"audio-one",
            "description: A tour & <overview>.\n")
    _lesson(project, "02-score", "Scoring", 2, b"audio-two")
    summary = _build(project)
    assert summary["episodes"] == 2 and summary["feed_url"] == PREFIX + "feed.xml"

    root = ET.parse(project / "site" / "feed.xml").getroot()
    assert root.tag == "rss" and root.get("version") == "2.0"
    ch = root.find("channel")
    assert ch.findtext("title") == "My <Lessons> & more"
    assert ch.findtext("language") == "en"
    assert ch.findtext(ITUNES + "author") == "Me"
    assert ch.findtext(ITUNES + "explicit") == "false" and ch.findtext(ITUNES + "type") == "episodic"
    assert ch.findtext("description")
    cover = ch.find(ITUNES + "image").get("href")
    assert cover.startswith(PREFIX + "cover-") and ch.findtext("image/url") == cover

    items = _items(project)
    one = items["elasticsearch/01-find"]
    assert one.findtext("title") == "Elasticsearch 1: How Elasticsearch finds your documents"
    assert one.findtext("description") == "A tour & <overview>."
    enc = one.find("enclosure")
    assert enc.get("type") == "audio/mpeg" and enc.get("length") == str(len(b"audio-one"))
    assert enc.get("url").startswith(PREFIX + "episodes/elasticsearch/01-find-")
    assert (project / "site" / enc.get("url").removeprefix(PREFIX)).read_bytes() == b"audio-one"
    assert one.findtext(ITUNES + "duration") == "0:12:34"
    assert one.find("guid").get("isPermaLink") == "false"
    # no description key: the script's chapter headings
    assert items["elasticsearch/02-score"].findtext("description") == "In this episode: Finding documents, Scoring"
    # the cover is square and big enough
    from PIL import Image
    w, h = Image.open(project / "site" / cover.removeprefix(PREFIX)).size
    assert w == h >= 1400


def test_outdated_lessons_stay_in_feed_without_mp3_they_do_not(project):
    _lesson(project, "01-find", "A", 1, b"a")
    stale = _lesson(project, "02-score", "B", 2, b"b")
    before = _build(project)
    guid_before = set(_items(project))
    stale.script_path.write_text("## Changed\n\nNow different.\n")  # audio no longer matches the script
    cfg = yaml.safe_load((project / "podcast.yaml").read_text())
    cfg["audio"] = {**(cfg.get("audio") or {}), "artist": "Someone else"}  # global audio change
    (project / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    summary = _build(project)
    assert summary["episodes"] == 2 and set(_items(project)) == guid_before
    states = {i["guid"]: i["state"] for i in summary["items"]}
    assert states["elasticsearch/02-score"] == "audio-outdated" and before["episodes"] == 2
    stale.out_path.unlink()  # no MP3: not in the feed
    assert set(_items_after(project)) == {"elasticsearch/01-find"}
    stale.notes.unlink()
    stale.script_path.unlink()
    assert set(_items_after(project)) == {"elasticsearch/01-find"}


def _items_after(root: Path):
    _build(root)
    return _items(root)


def test_control_characters_and_self_link(project):
    _lesson(project, "01-find", "Bad\\x0bTitle\\x01", 1, b"a")
    _build(project)  # parses below
    tree = ET.parse(project / "site" / "feed.xml")
    link = tree.getroot().find("channel/{http://www.w3.org/2005/Atom}link")
    assert link.get("rel") == "self" and link.get("href") == PREFIX + "feed.xml"
    assert "BadTitle" in _items(project)["elasticsearch/01-find"].findtext("title")


def test_url_path_encodes_segments():
    assert feed_mod.url_path("episodes/a b/c?d#e&f-\u00e9.mp3") == "episodes/a%20b/c%3Fd%23e%26f-%C3%A9.mp3"


def test_unreadable_mp3_names_the_lesson(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")

    def boom(p):
        raise feed_mod.FeedError(f"cannot read the duration of {p.name} with ffprobe: bad")
    monkeypatch.setattr(feed_mod, "probe_duration", boom)
    res = runner.invoke(app, ["feed"])
    assert res.exit_code == 1 and "01-find.md" in res.output and "Traceback" not in res.output


@pytest.mark.skipif(not shutil.which("rclone"), reason="rclone not installed")
def test_rerender_keeps_guid_and_pubdate_but_changes_url(project):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    _publish(project)
    before = _items(project)["elasticsearch/01-find"]
    old_url = before.find("enclosure").get("url")

    # re-render: new audio, same lesson; a new lesson appears later
    lesson.out_path.write_bytes(b"second render")
    _lesson(project, "02-score", "B", 2, b"b")
    _publish(project, now=T0 + timedelta(days=3))
    items = _items(project)
    after = items["elasticsearch/01-find"]
    assert after.findtext("guid") == before.findtext("guid")
    assert after.findtext("pubDate") == before.findtext("pubDate")
    assert after.find("enclosure").get("url") != old_url
    assert items["elasticsearch/02-score"].findtext("pubDate") != after.findtext("pubDate")
    # the superseded audio is gone from site/
    assert not (project / "site" / old_url.removeprefix(PREFIX)).exists()
    # the manifest is in the bucket, cached in the gitignored site/ folder
    assert "site/" in (Path(__file__).parents[1] / ".gitignore").read_text()
    assert (project / "site" / ".published.json").exists() and (dest / ".published.json").exists()


def test_new_batch_orders_by_episode(project):
    _lesson(project, "02-score", "B", 2, b"b")
    _lesson(project, "01-find", "A", 1, b"a")
    _build(project)
    titles = [i.findtext("title") for i in ET.parse(project / "site" / "feed.xml").getroot().iter("item")]
    assert titles == ["Elasticsearch 2: B", "Elasticsearch 1: A"]  # newest first, episode 1 published first


def test_custom_cover(project):
    from PIL import Image
    Image.new("RGB", (1400, 1400), "red").save(project / "mine.png")
    _edit_config(project, cover="mine.png")
    _lesson(project, "01-find", "A", 1, b"a")
    _build(project)
    covers = list((project / "site").glob("cover-*"))
    assert len(covers) == 1 and Image.open(covers[0]).getpixel((5, 5)) == (255, 0, 0)


def test_check_validates_publish_and_description(project):
    lesson = _lesson(project, "01-find", "A", 1, b"a", "description: ''\n")
    assert any("description must be non-empty" in p for p in check_lesson(lesson))
    ok = _lesson(project, "02-x", "B", 2, b"b", "description: fine\n")
    assert check_lesson(ok) == []

    _edit_config(project, remote="", base_url="ftp://x", cover="missing.png", bogus=1, title=5)
    text = "\n".join(check_lesson(Lesson.load(ok.notes)))
    for needle in ("publish.remote", "publish.base_url", "publish.cover: file", "publish.bogus", "publish.title"):
        assert needle in text


def test_feed_command_json_and_missing_base_url(project):
    _lesson(project, "01-find", "A", 1, b"a")
    res = runner.invoke(app, ["feed", "--json"])
    assert res.exit_code == 0, res.output
    assert json.loads(res.stdout)["episodes"] == 1

    _edit_config(project, base_url=None)
    res = runner.invoke(app, ["feed"])
    assert res.exit_code == 1 and "publish.base_url" in res.output and "README" in res.output


class FakeRclone:
    def __init__(self, fail_on: int | None = None):
        self.calls: list[list[str]] = []
        self.envs: list[dict | None] = []
        self.fail_on = fail_on

    def __call__(self, cmd, **kw):
        if cmd[0] != "rclone":
            return subprocess.run(cmd, **kw)
        self.calls.append(cmd)
        self.envs.append(kw.get("env"))
        return subprocess.CompletedProcess(cmd, 1 if self.fail_on == len(self.calls) else 0, "", "boom")


def test_publish_uploads_audio_before_feed(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    fake = FakeRclone()
    monkeypatch.setattr(feed_mod.subprocess, "run", fake)
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 0, res.output
    out = json.loads(res.stdout)
    assert out["published"] and out["remote"] == "r2:lessons"
    fetch, _feedfetch, copy, feed, manifest = fake.calls
    assert fetch[1] == "copyto" and fetch[2] == "r2:lessons/.published.json"
    assert copy[1] == "copy" and copy[3] == "r2:lessons" and "--checksum" in copy and "--files-from" in copy
    assert feed[1] == "copyto" and feed[2].endswith("site/feed.xml") and feed[3] == "r2:lessons/feed.xml"
    assert manifest[3] == "r2:lessons/.published.json"
    assert out["episodes"] == 1 and out["new_episodes"] == 1 and out["updated_episodes"] == 0
    assert out["pruned"] == [] and out["feed_url"] == PREFIX + "feed.xml"


def test_publish_failures_are_clear(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: None)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "rclone is not installed" in res.output
    assert not (project / "site").exists()  # nothing is built when the setup is incomplete

    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)
    _edit_config(project, remote=None)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "publish.remote" in res.output and "README" in res.output

    _edit_config(project, remote="r2:lessons", base_url=None)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "publish.base_url" in res.output

    _edit_config(project, base_url=PREFIX)
    fake = FakeRclone(fail_on=3)
    monkeypatch.setattr(feed_mod.subprocess, "run", fake)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "rclone failed" in res.output and "boom" in res.output
    assert len(fake.calls) == 3  # feed.xml is not uploaded after a failed audio upload
    assert not (project / "site" / ".published.json").exists()  # a failed upload records no dates


@pytest.mark.skipif(not shutil.which("rclone"), reason="rclone not installed")
def test_publish_to_local_rclone_destination(project, tmp_path_factory):
    dest = tmp_path_factory.mktemp("bucket")
    _lesson(project, "01-find", "A", 1, b"a")
    _edit_config(project, remote=str(dest))
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 0, res.output
    assert (dest / "feed.xml").exists() and list((dest / "episodes").rglob("*.mp3"))
    assert (dest / ".published.json").exists() and not list(dest.glob(".*.tmp"))


@pytest.mark.skipif(not shutil.which("rclone"), reason="rclone not installed")
def test_awkward_file_name_url_resolves_to_uploaded_object(project, tmp_path_factory):
    from urllib.parse import unquote
    dest = tmp_path_factory.mktemp("bucket2")
    lesson = _lesson(project, "01 Intro? #1 & \u00fc", "A", 1, b"audio-bytes")
    _edit_config(project, remote=str(dest))
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 0, res.output
    item = _items(project)["elasticsearch/" + lesson.slug]
    enc = item.find("enclosure")
    key = unquote(enc.get("url").removeprefix(PREFIX))
    assert (dest / key).is_file() and (dest / key).stat().st_size == int(enc.get("length"))


# ---------- stable identity and status ----------

def _status(lesson_path) -> str:
    from podcasts.project import lesson_status
    return lesson_status(Lesson.load(lesson_path))["state"]


def _set_hash(lesson: Lesson, value: str) -> None:
    lesson.script_path.write_text(f"---\nnotes_hash: {value}\n---\n\n## A\n\nHello there.\n")
    (lesson.build_dir / "rendered.hash").write_text(render_hash(lesson))


def test_feed_only_edit_keeps_lesson_done(project):
    lesson = _lesson(project, "01-a", "A", 1, b"mp3")
    _set_hash(lesson, lesson.notes_hash)
    assert _status(lesson.notes) == "done"
    lesson.notes.write_text(lesson.notes.read_text().replace("episode: 1\n", "episode: 1\ndescription: Hi\n"))
    assert _status(lesson.notes) == "done"
    lesson.notes.write_text(lesson.notes.read_text().replace("Notes &", "Other notes &"))
    assert _status(lesson.notes) == "script-outdated"


def test_script_key_edit_makes_script_outdated(project):
    lesson = _lesson(project, "01-a", "A", 1, b"mp3")
    _set_hash(lesson, lesson.notes_hash)
    lesson.notes.write_text(lesson.notes.read_text().replace('title: "A"', 'title: "B"'))
    assert _status(lesson.notes) == "script-outdated"


def test_legacy_notes_hash_still_accepted(project):
    lesson = _lesson(project, "01-a", "A", 1, b"mp3")
    _set_hash(lesson, lesson.legacy_notes_hash)
    assert _status(lesson.notes) == "done"


def test_legacy_script_migrates_and_survives_description_edit(project):
    lesson = _lesson(project, "01-a", "A", 1, b"mp3")
    _set_hash(lesson, lesson.legacy_notes_hash)
    body = lesson.script_path.read_text().split("---\n", 2)[2]
    assert _status(lesson.notes) == "done"  # migrates on read
    text = lesson.script_path.read_text()
    assert f"notes_hash: {lesson.notes_hash}" in text and text.split("---\n", 2)[2] == body
    lesson.notes.write_text(lesson.notes.read_text().replace("episode: 1\n", "episode: 1\ndescription: Hi\n"))
    assert _status(lesson.notes) == "done"


def test_render_stamp_uses_inputs_at_render_start(project, monkeypatch):
    from podcasts import render as render_mod
    from podcasts.project import lesson_status

    lesson = _lesson(project, "01-a", "A", 1, b"mp3")
    before = render_hash(lesson)

    def synth(model_id, text, ref_wav, ref_text, temperature, seed, language):
        import numpy as np
        lesson.script_path.write_text(lesson.script_path.read_text() + "\nAn edit during the render.\n")
        return np.zeros(2400, dtype="float32"), 24000

    monkeypatch.setattr(render_mod, "_synth", synth)
    monkeypatch.setattr(render_mod, "transcribe", lambda path, model_id=None: "x")
    monkeypatch.setattr(render_mod, "word_error_rate", lambda a, b: 0.0)
    monkeypatch.setattr(render_mod, "_encode", lambda wav, out, *a, **k: out.write_bytes(b"mp3"))
    render_mod.render_lesson(lesson, log=lambda m: None)
    assert (lesson.build_dir / "rendered.hash").read_text() == before
    assert lesson_status(Lesson.load(lesson.notes))["state"] == "audio-outdated"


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
    path.write_text(f"---\ntitle: T\nseries: {series}\n{extra}---\n\nBody.\n")
    return path


def _check_json(root: Path):
    res = runner.invoke(app, ["check", "--json"])
    return res, json.loads(res.stdout)


def test_check_reports_collisions_naming_both_files(project):
    _plain(project, "a/01-x.md", "Foo Bar")
    _plain(project, "b/01-x.md", "foo-bar")
    _plain(project, "c/02-y.md", "日本語")
    _plain(project, "d/02-y.md", "中文")
    res, out = _check_json(project)
    assert res.exit_code == 1
    msgs = " ".join(out["lessons/a/01-x.md"])
    assert "lessons/b/01-x.md" in msgs and "01-x.md" in msgs
    assert any("lessons/c/02-y.md" in m for m in out["lessons/d/02-y.md"])


def test_render_and_feed_refuse_collisions(project):
    _plain(project, "a/01-x.md", "Foo Bar")
    _plain(project, "b/01-x.md", "foo-bar")
    res = runner.invoke(app, ["render"])
    assert res.exit_code == 1 and "lessons/a/01-x.md" in res.output + (res.stderr or "")
    with pytest.raises(feed_mod.FeedError, match="collide"):
        _build(project)


def test_same_site_file_name_is_a_collision(project):
    _plain(project, "s/01 Intro.md", "S")
    _plain(project, "s/01-intro.md", "S")
    _, out = _check_json(project)
    assert any("feed file name" in m and "01-intro.md" in m for m in out["lessons/s/01 Intro.md"])
    with pytest.raises(feed_mod.FeedError, match="feed file name"):
        _build(project)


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


R2_VALUES = {"R2_ACCOUNT_ID": "acct123", "R2_ACCESS_KEY_ID": "key-id-secret", "R2_SECRET_ACCESS_KEY": "sec-value-xyz"}


@pytest.fixture
def no_r2_env(monkeypatch):
    for key in R2_VALUES:
        monkeypatch.delenv(key, raising=False)


def _write_env(root: Path, **values) -> None:
    (root / ".env").write_text("".join(f"{k}={v}\n" for k, v in values.items()))


def test_r2_bucket_from_env_file(project, monkeypatch, no_r2_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, **R2_VALUES)
    _edit_config(project, remote="lessons/feed")
    fake = FakeRclone()
    monkeypatch.setattr(feed_mod.subprocess, "run", fake)
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 0, res.output
    assert json.loads(res.stdout)["remote"] == "podcastr2:lessons/feed"
    fetch, _feedfetch, copy, feed, _ = fake.calls
    assert copy[3] == "podcastr2:lessons/feed" and feed[3] == "podcastr2:lessons/feed/feed.xml"
    env = fake.envs[0]
    assert env["RCLONE_CONFIG_PODCASTR2_TYPE"] == "s3"
    assert env["RCLONE_CONFIG_PODCASTR2_PROVIDER"] == "Cloudflare"
    assert env["RCLONE_CONFIG_PODCASTR2_ACCESS_KEY_ID"] == "key-id-secret"
    assert env["RCLONE_CONFIG_PODCASTR2_SECRET_ACCESS_KEY"] == "sec-value-xyz"
    assert env["RCLONE_CONFIG_PODCASTR2_ENDPOINT"] == "https://acct123.r2.cloudflarestorage.com"
    # secrets go through the environment only, never the command line, and no config file is named
    for cmd in fake.calls:
        assert not any(v in " ".join(cmd) for v in R2_VALUES.values())
        assert "--config" not in cmd
    assert "sec-value-xyz" not in res.output


def test_process_environment_overrides_env_file(project, monkeypatch, no_r2_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, **R2_VALUES)
    _edit_config(project, remote="lessons")
    monkeypatch.setenv("R2_SECRET_ACCESS_KEY", "from-process")
    fake = FakeRclone()
    monkeypatch.setattr(feed_mod.subprocess, "run", fake)
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)
    assert runner.invoke(app, ["publish"]).exit_code == 0
    assert fake.envs[0]["RCLONE_CONFIG_PODCASTR2_SECRET_ACCESS_KEY"] == "from-process"


def test_missing_r2_keys_are_named_without_values(project, monkeypatch, no_r2_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, R2_ACCOUNT_ID="acct123", R2_ACCESS_KEY_ID="key-id-secret")
    _edit_config(project, remote="lessons")
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "R2_SECRET_ACCESS_KEY" in res.output and "README" in res.output
    assert "key-id-secret" not in res.output and "acct123" not in res.output
    assert not (project / "site").exists()

    res = runner.invoke(app, ["check"])
    assert res.exit_code == 1 and "R2_SECRET_ACCESS_KEY" in res.output and "README" in res.output
    assert "key-id-secret" not in res.output

    _write_env(project, **R2_VALUES)
    assert runner.invoke(app, ["check"]).exit_code == 0


def test_rclone_error_redacts_secrets(project, monkeypatch, no_r2_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, **R2_VALUES)
    _edit_config(project, remote="lessons")
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)

    def leaky(cmd, **kw):
        return subprocess.CompletedProcess(cmd, 1, "", "auth failed for sec-value-xyz")

    monkeypatch.setattr(feed_mod.subprocess, "run", leaky)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "rclone failed" in res.output
    assert "sec-value-xyz" not in res.output and "***" in res.output


def test_explicit_remote_ignores_r2_keys(project, monkeypatch, no_r2_env):
    _lesson(project, "01-find", "A", 1, b"a")
    _write_env(project, R2_ACCOUNT_ID="acct123")  # partial keys do not matter for an explicit rclone remote
    fake = FakeRclone()
    monkeypatch.setattr(feed_mod.subprocess, "run", fake)
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)
    assert runner.invoke(app, ["publish"]).exit_code == 0
    assert fake.calls[2][3] == "r2:lessons" and "RCLONE_CONFIG_PODCASTR2_TYPE" not in fake.envs[0]
    assert runner.invoke(app, ["check"]).exit_code == 0


# ---------- safe repeatable publish ----------

needs_rclone = pytest.mark.skipif(not shutil.which("rclone"), reason="rclone not installed")


def _local_remote(root: Path) -> Path:
    dest = root.parent / (root.name + "-bucket")
    dest.mkdir(exist_ok=True)
    _edit_config(root, remote=str(dest))
    return dest


def _publish(root: Path, now=T0) -> dict:
    cfg = yaml.safe_load((root / "podcast.yaml").read_text())
    return feed_mod.publish_site(root, cfg, now=now)


def _remote_files(dest: Path) -> set[str]:
    return {p.relative_to(dest).as_posix() for p in dest.rglob("*") if p.is_file()}


def _feed_files_exist(dest: Path) -> bool:
    root = ET.parse(dest / "feed.xml").getroot()
    urls = [e.get("url") for e in root.iter("enclosure")]
    return all((dest / unquote(u.removeprefix(PREFIX))).is_file() for u in urls)


@needs_rclone
def test_pubdates_survive_deleting_site_and_feed_preview_records_none(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    first = _items(project)["elasticsearch/01-find"].findtext("pubDate")
    shutil.rmtree(project / "site")
    _lesson(project, "02-score", "B", 2, b"b")
    out = _publish(project, now=T0 + timedelta(days=9))
    items = _items(project)
    assert items["elasticsearch/01-find"].findtext("pubDate") == first and out["new_episodes"] == 1

    # a preview build never records dates: the cache and the bucket manifest stay as published
    _lesson(project, "03-new", "C", 3, b"c")
    cached = (project / "site" / ".published.json").read_text()
    remote = (dest / ".published.json").read_text()
    _build(project, now=T0 + timedelta(days=20))
    assert (project / "site" / ".published.json").read_text() == cached
    assert (dest / ".published.json").read_text() == remote
    assert "elasticsearch/03-new" not in cached


@needs_rclone
def test_failed_upload_records_no_dates(project, monkeypatch):
    _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    real = subprocess.run

    def fail_copy(cmd, **kw):
        if cmd[:2] == ["rclone", "copy"]:
            return subprocess.CompletedProcess(cmd, 1, "", "boom")
        return real(cmd, **kw)

    monkeypatch.setattr(feed_mod.subprocess, "run", fail_copy)
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "rclone failed" in json.loads(res.stdout)["error"]
    assert not (project / "site" / ".published.json").exists()


@pytest.mark.parametrize("bad, needle", [
    ("not json", "not valid JSON"),
    ("[]", "expected a JSON object"),
    ('{"episodes": []}', "'episodes' must be an object"),
    ('{"episodes": {"g": {"pub_date": 5}}}', "pub_date must be a date string"),
    ('{"episodes": {"g": {"pub_date": "yesterday"}}}', "not an ISO date"),
    ('{"episodes": {"g": {"pub_date": "2026-01-01T12:00:00"}}}', "no time zone"),
    ('{"episodes": {"g": {"pub_date": "2026-01-01T12:00:00+00:00", "audio": "../x"}}}', "audio must be a path"),
    ('{"episodes": {}, "cover": 3}', "'cover' must be a file name"),
])
@needs_rclone
def test_malformed_remote_manifest_is_a_clear_error(project, bad, needle):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    (dest / ".published.json").write_text(bad)
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and ".published.json" in res.output and needle in res.output
    assert "Traceback" not in res.output
    assert not (dest / "feed.xml").exists()


@needs_rclone
@pytest.mark.parametrize("step", ["copy", "feed", "manifest", "delete"])
def test_failure_after_each_step_keeps_remote_feed_valid(project, monkeypatch, step):
    dest = _local_remote(project)
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    _publish(project)
    lesson.out_path.write_bytes(b"second render")
    real = subprocess.run

    def wrapped(cmd, **kw):
        res = real(cmd, **kw)
        if cmd[:1] == ["rclone"]:
            kind = cmd[1]
            if kind == "copyto":
                kind = "feed" if cmd[2].endswith("feed.xml") else "manifest" if cmd[2].endswith(".new") else "fetch"
            if kind == step:  # the step itself ran; the failure comes right after it
                return subprocess.CompletedProcess(cmd, 1, "", "injected failure")
        return res

    monkeypatch.setattr(feed_mod.subprocess, "run", wrapped)
    with pytest.raises(feed_mod.FeedError, match="injected failure"):
        _publish(project, now=T0 + timedelta(days=1))
    assert _feed_files_exist(dest)


@needs_rclone
def test_remote_holds_exactly_manifest_files_plus_foreign_files(project):
    dest = _local_remote(project)
    (dest / "notes.txt").write_text("not ours")
    lesson = _lesson(project, "01-find", "A", 1, b"first")
    _publish(project)
    old_files = _remote_files(dest)
    lesson.out_path.write_bytes(b"second render")
    out = _publish(project, now=T0 + timedelta(days=1))
    files = _remote_files(dest)
    manifest = json.loads((dest / ".published.json").read_text())
    listed = {e["audio"] for e in manifest["episodes"].values()} | {manifest["cover"]}
    assert files == listed | {"feed.xml", ".published.json", "notes.txt"}
    assert len(out["pruned"]) == 1 and out["pruned"][0] in old_files and out["updated_episodes"] == 1
    # a changed cover is pruned as well
    _edit_config(project, title="Another title")
    old_cover = manifest["cover"]
    _publish(project, now=T0 + timedelta(days=2))
    assert old_cover not in _remote_files(dest)
    # an episode whose MP3 is gone is removed from the bucket
    lesson.out_path.unlink()
    _publish(project, now=T0 + timedelta(days=3))
    assert not list((dest / "episodes").rglob("*.mp3")) and (dest / "notes.txt").exists()


@needs_rclone
def test_stray_site_files_are_never_uploaded(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _build(project)
    (project / "site" / ".DS_Store").write_text("x")
    (project / "site" / "cover.tmp").write_text("x")
    (project / "site" / "episodes" / "elasticsearch" / "junk.txt").write_text("x")
    _publish(project)
    files = _remote_files(dest)
    assert all(f in ("feed.xml", ".published.json") or f.startswith(("cover-", "episodes/")) for f in files)
    assert not any(f.endswith(("junk.txt", ".DS_Store", "cover.tmp")) for f in files)


def test_truncated_site_copy_is_replaced_and_feed_uses_copied_bytes(project, monkeypatch):
    lesson = _lesson(project, "01-find", "A", 1, b"audio-bytes-original")
    _build(project)
    item = _items(project)["elasticsearch/01-find"].find("enclosure")
    mp3 = project / "site" / item.get("url").removeprefix(PREFIX)
    mp3.write_bytes(b"audio")  # truncated copy under the right name
    _build(project)
    assert mp3.read_bytes() == b"audio-bytes-original"

    # the render changes between collecting episodes and copying: the feed describes the copied bytes
    real = feed_mod.collect_episodes

    def racy(root, probe=True):
        eps = real(root, probe)
        lesson.out_path.write_bytes(b"a completely new render")
        return eps

    monkeypatch.setattr(feed_mod, "collect_episodes", racy)
    _build(project)
    enc = _items(project)["elasticsearch/01-find"].find("enclosure")
    copied = project / "site" / enc.get("url").removeprefix(PREFIX)
    assert copied.read_bytes() == b"a completely new render"
    assert int(enc.get("length")) == copied.stat().st_size
    assert feed_mod._file_digest(copied) in copied.name


def test_second_concurrent_run_fails_fast(project):
    _lesson(project, "01-find", "A", 1, b"a")
    with feed_mod.site_lock(project / "site"):
        res = runner.invoke(app, ["feed"])
        assert res.exit_code == 1 and "publish already running" in res.output
        res = runner.invoke(app, ["publish", "--json"])
        assert res.exit_code == 1 and "publish already running" in json.loads(res.stdout)["error"]
    assert runner.invoke(app, ["feed"]).exit_code == 0  # the lock is released afterwards


def test_expected_failures_are_json_errors_without_traceback(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: None)
    res = runner.invoke(app, ["publish", "--json"])
    assert res.exit_code == 1 and "rclone is not installed" in json.loads(res.stdout)["error"]
    _edit_config(project, base_url=None)
    res = runner.invoke(app, ["feed", "--json"])
    assert res.exit_code == 1 and "publish.base_url" in json.loads(res.stdout)["error"]
    (project / "podcast.yaml").write_text("publish: [unclosed")
    res = runner.invoke(app, ["feed", "--json"])
    assert res.exit_code == 2 and "error" in json.loads(res.stdout) and "Traceback" not in res.output


@needs_rclone
def test_dry_run_reports_new_changed_removed_offline(project):
    _local_remote(project)
    a = _lesson(project, "01-find", "A", 1, b"a")
    b = _lesson(project, "02-score", "B", 2, b"b")
    res = runner.invoke(app, ["publish", "--dry-run", "--json"])
    out = json.loads(res.stdout)
    assert res.exit_code == 0 and out["published"] is False and len(out["new"]) == 2
    assert not (project / "site").exists()  # nothing built, nothing uploaded

    _publish(project)
    out = json.loads(runner.invoke(app, ["publish", "--dry-run", "--json"]).stdout)
    assert out == {"published": True, "new": [], "changed": [], "removed": []}

    a.out_path.write_bytes(b"a re-rendered")
    b.out_path.unlink()
    _lesson(project, "03-new", "C", 3, b"c")
    out = json.loads(runner.invoke(app, ["publish", "--dry-run", "--json"]).stdout)
    assert [e["guid"] for e in out["changed"]] == ["elasticsearch/01-find"]
    assert [e["guid"] for e in out["new"]] == ["elasticsearch/03-new"]
    assert out["removed"] == [{"guid": "elasticsearch/02-score"}]


def test_legacy_local_state_seeds_first_publish_only(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    (project / "site").mkdir()
    (project / "site" / ".published.json").write_text(
        json.dumps({"elasticsearch/01-find": {"pub_date": "2020-05-05T05:05:05+00:00"}}))
    fake = FakeRclone()
    monkeypatch.setattr(feed_mod.subprocess, "run", fake)
    monkeypatch.setattr(feed_mod.shutil, "which", lambda n: "/usr/bin/" + n)
    assert runner.invoke(app, ["publish"]).exit_code == 0
    assert "2020" in _items(project)["elasticsearch/01-find"].findtext("pubDate")


@needs_rclone
def test_missing_manifest_with_live_feed_keeps_dates(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    first = _items(project)["elasticsearch/01-find"].findtext("pubDate")
    (dest / ".published.json").unlink()
    shutil.rmtree(project / "site")
    out = _publish(project, now=T0 + timedelta(days=30))
    assert _items(project)["elasticsearch/01-find"].findtext("pubDate") == first
    assert out["new_episodes"] == 0 and out["pruned"] == []


@needs_rclone
def test_unparsable_remote_feed_without_manifest_is_a_clear_error(project):
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    (dest / "feed.xml").write_text("<rss><broken")
    res = runner.invoke(app, ["publish"])
    assert res.exit_code == 1 and "feed.xml" in res.output and "cannot be parsed" in res.output
    assert "Traceback" not in res.output and not (project / "site" / ".published.json").exists()


def test_dry_run_never_runs_ffprobe(project, monkeypatch):
    _lesson(project, "01-find", "A", 1, b"a")
    _edit_config(project, remote="x:y")

    def boom(path):
        raise AssertionError("ffprobe must not run for unpublished changes")

    monkeypatch.setattr(feed_mod, "probe_duration", boom)
    res = runner.invoke(app, ["publish", "--dry-run", "--json"])
    out = json.loads(res.stdout)
    assert res.exit_code == 0 and len(out["new"]) == 1


@needs_rclone
def test_retry_after_failure_past_the_feed_keeps_dates_of_episodes_already_live(project, monkeypatch):
    """Found by the stateful suite: feed.xml went out, the manifest upload failed, the retry re-dated the episode."""
    dest = _local_remote(project)
    _lesson(project, "01-find", "A", 1, b"a")
    _publish(project)
    _lesson(project, "02-score", "B", 2, b"b")
    real = subprocess.run

    def fail_manifest(cmd, **kw):  # the manifest upload does not run at all
        if cmd[:2] == ["rclone", "copyto"] and cmd[2].endswith(".new"):
            return subprocess.CompletedProcess(cmd, 1, "", "injected failure")
        return real(cmd, **kw)

    monkeypatch.setattr(feed_mod.subprocess, "run", fail_manifest)
    with pytest.raises(feed_mod.FeedError, match="injected failure"):
        _publish(project, now=T0 + timedelta(days=1))
    monkeypatch.setattr(feed_mod.subprocess, "run", real)

    def dates():
        return {i.findtext("guid"): i.findtext("pubDate") for i in ET.parse(dest / "feed.xml").getroot().iter("item")}

    assert not (dest / ".published.json").read_text().count("02-score")  # the manifest never went out
    live = dates()
    _publish(project, now=T0 + timedelta(days=2))
    assert dates() == live and len(live) == 2
