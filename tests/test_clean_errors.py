"""Every `podcast ... --json` command fails with one {"error": ...} object on stdout and exit 1, never a traceback."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from typer.testing import CliRunner

from podcasts import project as project_mod
from podcasts.cli import app
from podcasts.project import FormatError, load_config

runner = CliRunner(mix_stderr=False) if "mix_stderr" in CliRunner.__init__.__code__.co_varnames else CliRunner()

LESSON = '---\nid: s-01-a\ntitle: "T"\nseries: S\n---\n\nSome notes.\n'
REPO = Path(__file__).parents[1]

JSON_COMMANDS = {
    "status": ["status", "--json"],
    "check": ["check", "--json"],
    "publish": ["publish", "--json"],
    "publish-dry-run": ["publish", "--dry-run", "--json"],
    "jobs": ["jobs", "--json"],
    "config": ["config", "lessons/s/01-a.md", "--json"],
    "voice-list": ["voice", "list", "--json"],
}


@pytest.fixture
def proj(tmp_path, monkeypatch):
    (tmp_path / "lessons" / "s").mkdir(parents=True)
    (tmp_path / "voices").mkdir()
    cfg = yaml.safe_load((REPO / "podcast.yaml").read_text())
    cfg["publish"]["prefix"] = None
    (tmp_path / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    (tmp_path / ".env").write_text("R2_S3_URL=https://acct.r2.cloudflarestorage.com/lessons\n"
                                   "R2_PUBLIC_URL=https://pub.example.dev\nR2_ACCESS_KEY_ID=k\nR2_SECRET_ACCESS_KEY=s\n")
    (tmp_path / "lessons" / "s" / "01-a.md").write_text(LESSON)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _break(proj: Path, how: str) -> str:
    """Make the project bad in one way; returns a word the message must contain."""
    cfg = yaml.safe_load((proj / "podcast.yaml").read_text())
    if how == "script-frontmatter":
        (proj / "lessons" / "s" / "01-a.script.md").write_text("---\nnotes_hash: x\nnever closed\n")
        return "frontmatter"
    if how == "no-tts":
        del cfg["tts"]
        (proj / "podcast.yaml").write_text(yaml.safe_dump(cfg))
        return "tts"
    if how == "yaml-list":
        (proj / "podcast.yaml").write_text("- a\n- b\n")
        return "mapping"
    (proj / "podcast.yaml").unlink()  # outside a project
    return "podcast.yaml"


def _assert_clean(res, needle: str) -> None:
    assert res.exit_code == 1, (res.stdout, res.stderr)
    assert "Traceback" not in res.stdout + (res.stderr or "")
    body = json.loads(res.stdout)  # exactly one JSON object
    assert list(body) == ["error"] and needle in body["error"], body


@pytest.mark.parametrize("how", ["script-frontmatter", "no-tts", "yaml-list", "no-project"])
@pytest.mark.parametrize("name", JSON_COMMANDS)
def test_bad_input_is_one_json_error(proj, name, how):
    if how == "script-frontmatter" and name in ("jobs", "voice-list", "publish", "publish-dry-run"):
        pytest.skip("these commands do not read the scripts of unrendered lessons")
    if how in ("no-tts", "yaml-list") and name == "voice-list":
        pytest.skip("voice list does not read the config")
    needle = _break(proj, how)
    _assert_clean(runner.invoke(app, JSON_COMMANDS[name]), needle)


def test_without_json_the_error_is_one_stderr_line(proj):
    _break(proj, "no-tts")
    res = runner.invoke(app, ["status"])
    assert res.exit_code == 1 and res.stdout == ""
    assert res.stderr.strip().count("\n") == 0 and "tts" in res.stderr and "Traceback" not in res.stderr


@pytest.mark.parametrize("name", ["status", "check", "jobs", "config", "voice-list"])
def test_unexpected_exception_is_a_json_error(proj, monkeypatch, name):
    def boom(*a, **k):
        raise RuntimeError("kaboom")

    import podcasts.cli as cli_mod
    import podcasts.jobs as jobs_mod
    import podcasts.voices as voices_mod

    monkeypatch.setattr(cli_mod, "lesson_status", boom)
    monkeypatch.setattr(cli_mod, "check_lesson", boom)
    monkeypatch.setattr(cli_mod, "config_report", boom)
    monkeypatch.setattr(jobs_mod, "current_job", boom)
    monkeypatch.setattr(voices_mod, "list_voices", boom)
    _assert_clean(runner.invoke(app, JSON_COMMANDS[name]), "kaboom")


@pytest.mark.parametrize("content,key", [
    (None, "tts"),                                   # no tts block
    ("tts: 5\n", "tts"),                             # not a mapping
    ("tts: {temperature: 0.5}\n", "tts.model"),      # no model
    ("tts: {model: m}\naudio: [1]\n", "audio"),      # section of the wrong type
    ("- x\n", "mapping"),
    ("a: [unclosed", "YAML"),
])
def test_invalid_config_names_the_key_at_load(tmp_path, content, key):
    (tmp_path / "podcast.yaml").write_text(content or "voice: v\n")
    with pytest.raises(FormatError, match=key):
        load_config(tmp_path)


def test_valid_config_loads_typed(tmp_path):
    (tmp_path / "podcast.yaml").write_text("tts: {model: m}\nvoice: v\n")
    cfg = load_config(tmp_path)
    assert cfg.tts == {"model": "m"} and cfg.data["voice"] == "v" and cfg.root == tmp_path
    assert project_mod.ProjectConfig is type(cfg)
