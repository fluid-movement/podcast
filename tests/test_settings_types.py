import subprocess
import sys
from pathlib import Path

import pytest

from podcasts.project import check_settings

BASE = {"voice": "v", "language": "English",
        "tts": {"temperature": 0.8, "seed": 7, "max_chunk_chars": 450},
        "check": {"max_wer": 0.12, "retries": 2},
        "audio": {"sentence_pause": 0.25, "paragraph_pause": 0.7, "section_pause": 1.6, "loudness": -16}}


def test_defaults_are_valid():
    assert check_settings(BASE) == []


@pytest.mark.parametrize("section,key,value,needle", [
    ("tts", "temperature", "abc", "tts.temperature must be a number"),
    ("tts", "temperature", 0, "tts.temperature must be between"),
    ("tts", "seed", 1.5, "tts.seed must be a whole number"),
    ("check", "max_wer", 1.5, "check.max_wer must be between"),
    ("audio", "paragraph_pause", -1, "audio.paragraph_pause must be between"),
    ("check", "retries", True, "check.retries must be a whole number"),
])
def test_bad_values_are_reported(section, key, value, needle):
    cfg = {**BASE, section: {**BASE[section], key: value}}
    assert any(needle in p for p in check_settings(cfg)), check_settings(cfg)


def test_set_rejects_bad_type(tmp_path: Path):
    root = Path(__file__).resolve().parent.parent
    (tmp_path / "podcast.yaml").write_text((root / "podcast.yaml").read_text())
    (tmp_path / "voices").mkdir()
    (tmp_path / "voices" / "lecturer_male.wav").write_bytes(b"")
    (tmp_path / "voices" / "lecturer_male.txt").write_text("hi\n")
    lesson = tmp_path / "lessons" / "s" / "01-a.md"
    lesson.parent.mkdir(parents=True)
    lesson.write_text("---\nid: s-01-a\ntitle: A\n---\nnotes\n")
    before = lesson.read_bytes()
    res = subprocess.run([sys.executable, "-m", "podcasts.cli", "set", str(lesson), "tts.temperature=abc"],
                         capture_output=True, text=True, cwd=tmp_path)
    assert res.returncode == 1, res.stdout + res.stderr
    assert "tts.temperature" in res.stdout + res.stderr
    assert lesson.read_bytes() == before
