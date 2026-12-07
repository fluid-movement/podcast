"""CLI machine interface: config sources, set round-trip, voice list, preview and progress events."""

from __future__ import annotations

import json
import re
import shutil
import wave
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from podcasts import render as render_mod
from podcasts.cli import app

runner = CliRunner(mix_stderr=False) if "mix_stderr" in CliRunner.__init__.__code__.co_varnames else CliRunner()

NOTES_BODY = "\n# Title\n\nSome notes with trailing spaces  \n\n- a list\n"
LESSON = f'---\nid: s-01-a\ntitle: "T"\nseries: S\nlength: 5min\ntts:\n  seed: 11\n---{NOTES_BODY}'
SCRIPT = "## One\n\nFirst chunk of speech.\n\n[pause 1s]\n\nSecond chunk of speech.\n\n## Two\n\nThird chunk.\n"


def _write_wav(path: Path, seconds: float = 1.0, sr: int = 24000) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.sin(np.arange(int(sr * seconds)) / 20) * 8000).astype("<i2").tobytes())


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "voices").mkdir()
    (tmp_path / "lessons" / "s").mkdir(parents=True)
    shutil.copy(Path(__file__).parents[1] / "podcast.yaml", tmp_path / "podcast.yaml")
    _write_wav(tmp_path / "voices" / "v1.wav", 2.0)
    (tmp_path / "voices" / "v1.txt").write_text("Reference text.\n")
    text = (tmp_path / "podcast.yaml").read_text().replace("voice: lecturer_male", "voice: v1")
    (tmp_path / "podcast.yaml").write_text(text.replace("pronunciations: pronunciations.yaml\n", ""))
    lesson = tmp_path / "lessons" / "s" / "01-a.md"
    lesson.write_text(LESSON)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_config_sources(project):
    lesson = project / "lessons" / "s" / "01-a.md"
    res = runner.invoke(app, ["config", str(lesson), "--json"])
    assert res.exit_code == 0, res.output
    data = json.loads(res.stdout)
    s = data["settings"]
    assert s["tts.seed"] == {"value": 11, "source": "lesson"}
    assert s["tts.temperature"]["source"] == "default"
    assert s["script.length"] == {"value": "5min", "source": "lesson"}
    assert s["script.audience"]["source"] == "default"
    assert s["title"]["source"] == "lesson"
    assert data["voice"]["name"] == "v1" and data["voice"]["exists"]
    assert data["paths"] == {"notes": "lessons/s/01-a.md", "script": "lessons/s/01-a.script.md",
                             "audio": None}  # no script yet: no plan
    assert data["state"] == "needs-script"


def test_set_round_trip_keeps_body(project):
    lesson = project / "lessons" / "s" / "01-a.md"
    res = runner.invoke(app, ["set", str(lesson), "tts.temperature=0.5", "voice=v1", "episode=3",
                              "pronounce={SQL: sequel}"])
    assert res.exit_code == 0, res.output
    text = lesson.read_text()
    assert text.endswith("---" + NOTES_BODY)
    meta = yaml.safe_load(text.split("---")[1])
    assert meta["tts"] == {"seed": 11, "temperature": 0.5}
    assert meta["episode"] == 3 and meta["pronounce"] == {"SQL": "sequel"}
    assert meta["title"] == "T" and meta["series"] == "S"
    cfg = json.loads(runner.invoke(app, ["config", str(lesson), "--json"]).stdout)["settings"]
    assert cfg["tts.temperature"] == {"value": 0.5, "source": "lesson"}


def test_set_invalid_exits_1_and_leaves_file(project):
    lesson = project / "lessons" / "s" / "01-a.md"
    for arg in ("voice=nobody", "format=dialogue"):
        res = runner.invoke(app, ["set", str(lesson), arg])
        assert res.exit_code == 1
        assert res.stderr.strip()
        assert lesson.read_text() == LESSON


def test_set_project(project):
    lesson = project / "lessons" / "s" / "01-a.md"
    res = runner.invoke(app, ["set", str(lesson), "--project", "tts.temperature=0.3"])
    assert res.exit_code == 0, res.output
    assert yaml.safe_load((project / "podcast.yaml").read_text())["tts"]["temperature"] == 0.3
    assert lesson.read_text() == LESSON


def test_voice_list_json(project):
    res = runner.invoke(app, ["voice", "list", "--json"])
    assert res.exit_code == 0, res.output
    assert json.loads(res.stdout) == [{"name": "v1", "seconds": 2.0, "transcript": "Reference text."}]


def test_preview_caches(project, monkeypatch):
    calls = []

    def fake_synth(model_id, text, ref_wav, ref_text, temperature, seed, language):
        calls.append(text)
        return np.sin(np.arange(24000) / 20).astype(np.float32) * 0.3, 24000

    monkeypatch.setattr(render_mod, "_synth", fake_synth)
    r1 = runner.invoke(app, ["preview", "v1", "--text", "Hello there."])
    assert r1.exit_code == 0, r1.output
    path = Path(r1.stdout.strip())
    assert path.exists() and path.parent == (project / "build" / "previews").resolve()
    r2 = runner.invoke(app, ["preview", "v1", "--text", "Hello there."])
    assert r2.stdout == r1.stdout and len(calls) == 1
    out = project / "copy" / "p.wav"
    r3 = runner.invoke(app, ["preview", "v1", "--text", "Hello there.", "--out", str(out)])
    assert r3.exit_code == 0 and out.exists() and len(calls) == 1
    runner.invoke(app, ["preview", "v1", "--text", "Other."])
    assert len(calls) == 2


def _mock_models(monkeypatch, heard_first_wrong: bool = False):
    attempts = {"n": 0}

    def fake_synth(model_id, text, ref_wav, ref_text, temperature, seed, language):
        return np.sin(np.arange(12000) / 20).astype(np.float32) * 0.3, 24000

    def fake_transcribe(path, model_id=None):
        attempts["n"] += 1
        return "garbage" if heard_first_wrong and attempts["n"] == 1 else "First chunk of speech."

    monkeypatch.setattr(render_mod, "_synth", fake_synth)
    monkeypatch.setattr(render_mod, "transcribe", fake_transcribe)
    monkeypatch.setattr(render_mod, "word_error_rate", lambda expected, heard: 0.0 if heard != "garbage" else 1.0)
    monkeypatch.setattr(render_mod, "_encode", lambda wav, out, *a, **k: (out.parent.mkdir(parents=True, exist_ok=True),
                                                                        out.write_bytes(b"mp3")))
    monkeypatch.setenv("PODCAST_NO_AWAKE", "1")


def _events(stdout: str) -> list[dict]:
    lines = [ln for ln in stdout.splitlines() if ln.strip()]
    return [json.loads(ln) for ln in lines]  # every stdout line must be JSON


def test_render_progress_events(project, monkeypatch):
    lesson = project / "lessons" / "s" / "01-a.md"
    lesson.with_name("01-a.script.md").write_text(SCRIPT)
    _mock_models(monkeypatch, heard_first_wrong=True)
    res = runner.invoke(app, ["render", str(lesson), "--progress-json"])
    assert res.exit_code == 0, res.stderr
    ev = _events(res.stdout)
    kinds = [e["event"] for e in ev]
    assert kinds[0] == "lesson_start" and ev[0]["total_chunks"] == 3
    assert kinds.count("chunk") == 3 and "retry" in kinds
    retry = next(e for e in ev if e["event"] == "retry")
    assert retry["index"] == 1 and retry["attempt"] == 1 and retry["wer"] == 1.0
    chunks = [e for e in ev if e["event"] == "chunk"]
    assert [c["index"] for c in chunks] == [1, 2, 3] and all(c["total"] == 3 for c in chunks)
    assert not any(c["cached"] for c in chunks) and chunks[0]["seconds_audio"] > 0
    assert kinds[-2:] == ["encoding", "lesson_done"]
    assert re.fullmatch(r"episodes/s-01-a\.[0-9a-f]{12}\.mp3", ev[-1]["audio"])

    # second run with --force re-assembles from the chunk cache
    res = runner.invoke(app, ["render", str(lesson), "--progress-json", "--force"])
    assert res.exit_code == 0, res.stderr
    assert all(e["cached"] for e in _events(res.stdout) if e["event"] == "chunk")


def test_render_progress_error_event(project, monkeypatch):
    lesson = project / "lessons" / "s" / "01-a.md"
    lesson.with_name("01-a.script.md").write_text("## One\n\n- a list item\n")
    _mock_models(monkeypatch)
    res = runner.invoke(app, ["render", str(lesson), "--progress-json"])
    assert res.exit_code == 1
    ev = _events(res.stdout)
    assert ev[-1]["event"] == "error" and ev[-1]["lesson"] == "01-a" and "fix these first" in ev[-1]["message"]


def test_set_preserves_comments(project):
    cfg = project / "podcast.yaml"
    cfg.write_text("# project docs\n" + cfg.read_text().replace("seed: 7", "seed: 7   # keep me"))
    lesson = project / "lessons" / "s" / "01-a.md"
    lesson.write_text(LESSON.replace("length: 5min", "# lesson comment\nlength: 5min"))
    res = runner.invoke(app, ["set", str(lesson), "length=8min", "tts.seed=12"])
    assert res.exit_code == 0, res.output
    text = lesson.read_text()
    assert "# lesson comment" in text and "length: 8min" in text and text.endswith("---" + NOTES_BODY)
    res = runner.invoke(app, ["set", str(lesson), "--project", "tts.temperature=0.4"])
    assert res.exit_code == 0, res.output
    new = cfg.read_text()
    assert new.startswith("# project docs\n") and "# keep me" in new
    assert "# voices/<name>.wav" in new or "# re-render chunks" in new
    assert "temperature: 0.4" in new
