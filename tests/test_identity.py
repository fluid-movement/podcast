"""Lesson identity (required frontmatter id), script inputs hash, protected hand edits, read-only status.

No claude, no TTS, no network: scriptgen's subprocess is faked, audio is placed with put_audio."""

from __future__ import annotations

import json
import shutil
import types
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from audio_helpers import put_audio
from podcasts import feed as feed_mod
from podcasts import project as project_mod
from podcasts import scriptgen
from podcasts.cli import app
from podcasts.project import Lesson, lesson_status

runner = CliRunner()
REPO = Path(__file__).parents[1]
BODY = "## Part one\n\nFirst spoken paragraph.\n\n## Part two\n\nSecond spoken paragraph.\n"
HINT = "id: elasticsearch-01-a"


def notes_text(id_: str | None = "elasticsearch-01-a", title="A", series="Elasticsearch", episode=1, extra="",
               body="Notes.\n") -> str:
    lines = ([f"id: {id_}"] if id_ else []) + [f'title: "{title}"', f"series: {series}", f"episode: {episode}"]
    return "---\n" + "\n".join(lines) + "\n" + extra + "---\n\n" + body


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "voices").mkdir()
    (tmp_path / "voices" / "v1.wav").write_bytes(b"wav-one")
    (tmp_path / "voices" / "v1.txt").write_text("Reference text.\n")
    (tmp_path / "prompts").mkdir()
    (tmp_path / "prompts" / "script_writer.md").write_text("Write well.\n")
    cfg = yaml.safe_load((REPO / "podcast.yaml").read_text())
    cfg["voice"] = "v1"
    cfg.pop("pronunciations", None)
    cfg["script"]["model"] = "sonnet"
    (tmp_path / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    (tmp_path / "lessons" / "es").mkdir(parents=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(feed_mod, "probe_duration", lambda p: 60.0)
    return tmp_path


@pytest.fixture(autouse=True)
def fake_claude(monkeypatch):
    """`claude -p` returns BODY; records every brief it was sent."""
    briefs: list[str] = []
    monkeypatch.setattr(scriptgen.shutil, "which", lambda name: "/fake/claude")

    def run(cmd, input=None, **kw):
        briefs.append(input)
        return types.SimpleNamespace(returncode=0, stdout=BODY, stderr="")

    monkeypatch.setattr(scriptgen.subprocess, "run", run)
    return briefs


def write_notes(root: Path, rel: str = "es/01-a.md", **kw) -> Path:
    path = root / "lessons" / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(notes_text(**kw))
    return path


def written(root: Path, rel: str = "es/01-a.md", **kw) -> Lesson:
    """Notes plus the script claude (faked) writes for them."""
    lesson = Lesson.load(write_notes(root, rel, **kw))
    scriptgen.generate_script(lesson, log=lambda m: None)
    return Lesson.load(lesson.notes)


def snapshot(root: Path) -> dict[str, tuple[int, bytes]]:
    return {str(p.relative_to(root)): (p.stat().st_mtime_ns, p.read_bytes())
            for p in sorted(root.rglob("*")) if p.is_file()}


def state(path: Path) -> str:
    return lesson_status(Lesson.load(path))["state"]


# ---------- required id ----------

@pytest.mark.parametrize("cmd", [["check"], ["script"], ["render"], ["status", "--json"]])
def test_commands_refuse_a_lesson_without_id_and_never_write_notes(project, cmd, fake_claude):
    notes = write_notes(project, id_=None)
    before = snapshot(project)
    res = runner.invoke(app, cmd)
    out = res.output
    if cmd[0] != "status":
        assert res.exit_code == 1, out
    assert HINT in out
    assert snapshot(project) == before and "id:" not in notes.read_text()
    assert fake_claude == []  # nothing was sent to claude


def test_check_rejects_a_malformed_id(project):
    write_notes(project, id_="Not A Slug")
    res = runner.invoke(app, ["check", "--json"])
    assert res.exit_code == 1 and "must be lowercase" in json.loads(res.stdout)["lessons/es/01-a.md"][0]


def test_duplicate_ids_are_reported_naming_both_files(project):
    write_notes(project, "es/01-a.md", id_="same")
    write_notes(project, "other/02-b.md", id_="same")
    res = runner.invoke(app, ["check", "--json"])
    out = json.loads(res.stdout)
    assert res.exit_code == 1
    assert any("lessons/other/02-b.md" in m for m in out["lessons/es/01-a.md"])
    assert any("lessons/es/01-a.md" in m for m in out["lessons/other/02-b.md"])
    assert not hasattr(project_mod, "lesson_collisions")
    res = runner.invoke(app, ["render"])
    assert res.exit_code == 1 and "lessons/es/01-a.md" in res.output


# ---------- renames and moves ----------

def test_moving_notes_keeps_id_script_audio_and_guid(project):
    lesson = written(project)
    put_audio(lesson, b"mp3")
    assert state(lesson.notes) == "done"
    guid = feed_mod.collect_episodes(project, probe=False)[0].guid
    old_script = lesson.script_path

    moved = project / "lessons" / "networking" / "05-renamed.md"
    moved.parent.mkdir(parents=True)
    shutil.move(lesson.notes, moved)
    moved.write_text(moved.read_text().replace("series: Elasticsearch", "series: Other series")
                     .replace('title: "A"', 'title: "Another"'))

    lesson2 = Lesson.load(moved)
    assert lesson2.id == lesson.id
    assert lesson2.script_path == old_script and old_script.exists()  # paired by id, not file stem
    assert state(moved) == "done"
    episode = feed_mod.collect_episodes(project, probe=False)[0]
    assert episode.guid == guid == lesson.id
    assert episode.audio.name.startswith(f"{lesson.id}.")


# ---------- script inputs ----------

def test_title_series_episode_edits_do_not_stale_the_script_but_body_does(project, fake_claude):
    lesson = written(project)
    put_audio(lesson, b"mp3")
    assert state(lesson.notes) == "done"
    for old, new in [('title: "A"', 'title: "A typo fixed"'), ("series: Elasticsearch", "series: Search"),
                     ("episode: 1", "episode: 7")]:
        lesson.notes.write_text(lesson.notes.read_text().replace(old, new))
        assert state(lesson.notes) == "done", new
    lesson.notes.write_text(lesson.notes.read_text().replace("Notes.", "Other notes."))
    assert state(lesson.notes) == "script-outdated"


def test_prompt_audience_length_edits_stale_the_script(project):
    lesson = written(project, extra="prompt: stress joins\naudience: juniors\nlength: 10min\n")
    assert state(lesson.notes) == "needs-audio"
    for key, a, b in [("prompt", "stress joins", "stress shards"), ("audience", "juniors", "seniors"),
                      ("length", "10min", "20min")]:
        text = lesson.notes.read_text()
        lesson.notes.write_text(text.replace(a, b))
        assert state(lesson.notes) == "script-outdated", key
        lesson.notes.write_text(text)
        assert state(lesson.notes) == "needs-audio", key


def test_brief_has_no_title_series_or_episode(project):
    lesson = Lesson.load(write_notes(project, title="Secret Title", series="Secret Series", episode=42))
    brief = scriptgen.build_brief(lesson)
    assert "Secret" not in brief and "42" not in brief and "Notes." in brief


def test_script_frontmatter_is_id_inputs_body_sha(project, fake_claude):
    lesson = written(project)
    meta = project_mod.script_meta(lesson.script_path)
    assert meta["id"] == lesson.id and meta["inputs"] == lesson.script_inputs
    assert meta["body_sha"] == project_mod.script_body_sha(lesson.script_path.read_text())
    assert "title" not in meta and "notes_hash" not in meta


# ---------- hand edits ----------

def test_regenerating_a_hand_edited_script_refuses_without_force(project, fake_claude):
    lesson = written(project)
    original = lesson.script_path.read_text()
    assert lesson_status(lesson)["hand_edited"] is False
    lesson.script_path.write_text(original.replace("First spoken", "My own"))
    assert lesson_status(lesson)["hand_edited"] is True
    edited = lesson.script_path.read_text()

    with pytest.raises(scriptgen.HandEdited):
        scriptgen.generate_script(lesson, log=lambda m: None)
    assert lesson.script_path.read_text() == edited

    res = runner.invoke(app, ["script", "--force", str(lesson.notes)])
    assert res.exit_code == 0, res.output
    prev = lesson.script_path.with_name(lesson.script_path.name + ".prev")
    assert prev.read_text() == edited
    assert "My own" not in lesson.script_path.read_text()
    assert lesson_status(Lesson.load(lesson.notes))["hand_edited"] is False


def test_script_command_refuses_a_stale_hand_edited_script_without_force(project, fake_claude):
    lesson = written(project)
    lesson.script_path.write_text(lesson.script_path.read_text().replace("First spoken", "My own"))
    lesson.notes.write_text(lesson.notes.read_text().replace("Notes.", "Changed notes."))
    edited = lesson.script_path.read_text()
    n = len(fake_claude)
    res = runner.invoke(app, ["script", str(lesson.notes)])
    assert res.exit_code == 1 and "edited by hand" in res.output
    assert lesson.script_path.read_text() == edited and len(fake_claude) == n


def test_script_command_regenerates_a_stale_unedited_script_and_skips_a_fresh_one(project, fake_claude):
    lesson = written(project)
    n = len(fake_claude)
    res = runner.invoke(app, ["script", str(lesson.notes)])
    assert res.exit_code == 0 and "skip" in res.output and len(fake_claude) == n
    lesson.notes.write_text(lesson.notes.read_text().replace("Notes.", "Changed notes."))
    res = runner.invoke(app, ["script", str(lesson.notes)])
    assert res.exit_code == 0 and len(fake_claude) == n + 1
    assert state(lesson.notes) == "needs-audio"


# ---------- prompt / model notice ----------

def test_prompt_or_model_change_gives_one_notice_and_stales_nothing(project, fake_claude):
    a = written(project, "es/01-a.md", id_="es-a")
    b = written(project, "es/02-b.md", id_="es-b")
    for les in (a, b):
        put_audio(les, b"mp3")
    res = runner.invoke(app, ["status"])
    assert "older prompt" not in res.output

    (project / "prompts" / "script_writer.md").write_text("Write differently.\n")
    res = runner.invoke(app, ["status"])
    assert res.output.count("2 scripts written with an older prompt or model") == 1
    assert "done" in res.output and "script-outdated" not in res.output
    check = json.loads(runner.invoke(app, ["check", "--json"]).stdout)
    assert any("2 scripts written with an older prompt or model" in w for w in check["_warnings"])

    cfg = yaml.safe_load((project / "podcast.yaml").read_text())
    (project / "prompts" / "script_writer.md").write_text("Write well.\n")
    assert "older prompt" not in runner.invoke(app, ["status"]).output
    cfg["script"]["model"] = "opus"
    (project / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    res = runner.invoke(app, ["status"])
    assert "2 scripts written with an older prompt or model" in res.output and "script-outdated" not in res.output


def test_check_reports_an_unpinned_script_model(project):
    write_notes(project)
    assert not any("script.model" in w for w in json.loads(runner.invoke(app, ["check", "--json"]).stdout).get("_warnings", []))
    cfg = yaml.safe_load((project / "podcast.yaml").read_text())
    cfg["script"]["model"] = None
    (project / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    out = json.loads(runner.invoke(app, ["check", "--json"]).stdout)
    assert any("script.model is not set" in w for w in out["_warnings"])


# ---------- status is read-only ----------

def test_status_and_check_write_nothing(project, fake_claude):
    lesson = written(project)
    put_audio(lesson, b"mp3")
    # a legacy script (old notes_hash, no id) and notes without id must not be migrated on read
    write_notes(project, "es/02-legacy.md", id_="es-legacy")
    (project / "lessons" / "es" / "02-legacy.script.md").write_text("---\nnotes_hash: abc\n---\n\n" + BODY)
    write_notes(project, "es/03-noid.md", id_=None)
    before = snapshot(project)
    for cmd in (["status"], ["status", "--json"], ["check"], ["check", "--json"]):
        runner.invoke(app, cmd)
        assert snapshot(project) == before, cmd
