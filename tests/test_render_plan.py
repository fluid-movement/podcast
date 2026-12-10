"""The render plan: one function decides audio staleness, the chunk cache and the MP3 name. Fake TTS only."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import pytest
import yaml
from typer.testing import CliRunner

from audio_helpers import tone
from podcasts import render as render_mod
from podcasts.cli import app
from podcasts.plan import audio_path, chunk_cache_dir, episode_files, plan
from podcasts.project import Lesson, lesson_status

runner = CliRunner()
REPO = Path(__file__).parents[1]
LONG = ("The first sentence of a long paragraph is here. The second sentence follows it closely. "
        "The third sentence keeps going for a while. The fourth sentence finishes the paragraph now. "
        "Elasticsearch stores documents.")
SCRIPT = f"""---
model: sonnet
---

## Finding documents

Hello there.

{LONG}

[pause 2s]

Second paragraph of speech.

## Scoring

More speech here.
"""
NOTES = '---\nid: es-01-a\ntitle: "A"\nseries: Elasticsearch\nepisode: 1\n---\n\nNotes.\n'


@pytest.fixture
def project(tmp_path, monkeypatch):
    (tmp_path / "voices").mkdir()
    (tmp_path / "voices" / "v1.wav").write_bytes(b"wav-one")
    (tmp_path / "voices" / "v1.txt").write_text("Reference text.\n")
    cfg = yaml.safe_load((REPO / "podcast.yaml").read_text())
    cfg["voice"] = "v1"
    cfg["tts"]["max_chunk_chars"] = 200  # the long paragraph splits: sentence pauses exist
    cfg["pronunciations"] = "pronunciations.yaml"
    (tmp_path / "podcast.yaml").write_text(yaml.safe_dump(cfg))
    (tmp_path / "pronunciations.yaml").write_text("{}\n")
    d = tmp_path / "lessons" / "es"
    d.mkdir(parents=True)
    (d / "01-a.md").write_text(NOTES)
    (d / "01-a.script.md").write_text(SCRIPT)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _lesson(root: Path) -> Lesson:
    return Lesson.load(root / "lessons" / "es" / "01-a.md")


def _edit_cfg(root: Path, fn) -> None:
    cfg = yaml.safe_load((root / "podcast.yaml").read_text())
    fn(cfg)
    (root / "podcast.yaml").write_text(yaml.safe_dump(cfg))


def _edit_script(root: Path, old: str, new: str) -> None:
    f = root / "lessons" / "es" / "01-a.script.md"
    assert old in f.read_text()
    f.write_text(f.read_text().replace(old, new))


def _edit_notes(root: Path, old: str, new: str) -> None:
    f = root / "lessons" / "es" / "01-a.md"
    assert old in f.read_text()
    f.write_text(f.read_text().replace(old, new))


def _set(path: str, value):
    def fn(cfg):
        node = cfg
        parts = path.split(".")
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value
    return lambda root: _edit_cfg(root, fn)


AUDIO_CHANGES = {
    "voice wav": lambda r: (r / "voices" / "v1.wav").write_bytes(b"wav-two"),
    "voice txt": lambda r: (r / "voices" / "v1.txt").write_text("Other reference.\n"),
    "language": _set("language", "Spanish"),
    "pronunciations": lambda r: (r / "pronunciations.yaml").write_text("Elasticsearch: Elastic search\n"),
    "tts.model": _set("tts.model", "other/model"),
    "tts.temperature": _set("tts.temperature", 0.5),
    "tts.seed": _set("tts.seed", 8),
    "tts.max_chunk_chars": _set("tts.max_chunk_chars", 400),
    "audio.sentence_pause": _set("audio.sentence_pause", 0.3),
    "audio.paragraph_pause": _set("audio.paragraph_pause", 0.9),
    "audio.section_pause": _set("audio.section_pause", 2.0),
    "audio.loudness": _set("audio.loudness", -18),
    "audio.bitrate": _set("audio.bitrate", "96k"),
    "script text": lambda r: _edit_script(r, "Hello there.", "Hello again."),
    "script pause": lambda r: _edit_script(r, "[pause 2s]", "[pause 3s]"),
    "script heading": lambda r: _edit_script(r, "## Scoring", "## Ranking"),
}
FEED_ONLY_CHANGES = {
    "title": lambda r: _edit_notes(r, 'title: "A"', 'title: "Another"'),
    "series": lambda r: _edit_notes(r, "series: Elasticsearch", "series: Other"),
    "episode": lambda r: _edit_notes(r, "episode: 1", "episode: 7"),
    "description": lambda r: _edit_notes(r, "episode: 1\n", "episode: 1\ndescription: New text\n"),
    "audio.artist": _set("audio.artist", "Someone else"),
    "tts.max_batch": _set("tts.max_batch", 4),  # batching never changes a chunk key
    "check.max_wer": _set("check.max_wer", 0.3),
    "check.retries": _set("check.retries", 5),
    "check.stt_model": _set("check.stt_model", "other/whisper"),
    "script frontmatter": lambda r: _edit_script(r, "model: sonnet", "model: opus\nid: 01XYZ"),
    "notes body": lambda r: _edit_notes(r, "Notes.", "Different notes."),
}


@pytest.mark.parametrize("name", AUDIO_CHANGES)
def test_each_audio_input_changes_plan_hash(project, name):
    before = plan(_lesson(project)).plan_hash
    AUDIO_CHANGES[name](project)
    assert plan(_lesson(project)).plan_hash != before


@pytest.mark.parametrize("name", FEED_ONLY_CHANGES)
def test_feed_only_inputs_keep_plan_hash(project, name):
    before = plan(_lesson(project)).plan_hash
    FEED_ONLY_CHANGES[name](project)
    assert plan(_lesson(project)).plan_hash == before


def test_every_tts_and_audio_key_is_covered():
    cfg = yaml.safe_load((REPO / "podcast.yaml").read_text())
    audio_keys = {f"audio.{k}" for k in cfg["audio"]}
    tts_keys = {f"tts.{k}" for k in cfg["tts"]}
    covered = set(AUDIO_CHANGES) | set(FEED_ONLY_CHANGES)
    assert (audio_keys | tts_keys) <= covered


def test_plan_is_pure(project):
    before = {p: p.read_bytes() for p in project.rglob("*") if p.is_file()}
    assert plan(_lesson(project)).plan_hash == plan(_lesson(project)).plan_hash
    assert {p: p.read_bytes() for p in project.rglob("*") if p.is_file()} == before


# ---------- rendering against the plan ----------

class FakeTTS:
    def __init__(self, monkeypatch, fake_engine, real_encode: bool = False):
        self.texts: list[str] = []
        self.ref_bytes: list[bytes] = []
        self.on_call = None
        self.encoded_to: list[Path] = []
        fake_engine.behavior = self.synth
        monkeypatch.setattr(render_mod, "transcribe", lambda path, model_id=None: "x")
        monkeypatch.setattr(render_mod, "word_error_rate", lambda a, b: 0.0)
        if not real_encode:
            monkeypatch.setattr(render_mod, "_encode", self.encode)

    def synth(self, text, ref_wav, ref_text, temperature, seed, language):
        self.texts.append(text)
        self.ref_bytes.append(Path(ref_wav).read_bytes())
        if self.on_call:
            self.on_call(len(self.texts))
        return tone(12000), 24000

    def encode(self, wav, out, *a, **k):
        self.encoded_to.append(out)
        out.write_bytes(b"mp3")


def _render(root: Path) -> Path:
    return render_mod.render_lesson(_lesson(root), log=lambda m: None)


def test_render_twice_synthesizes_nothing_the_second_time(project, monkeypatch, fake_engine):
    tts = FakeTTS(monkeypatch, fake_engine)
    first = _render(project)
    n = len(plan(_lesson(project)).chunks)
    assert len(tts.texts) == n and first == audio_path(_lesson(project), plan(_lesson(project)))
    assert lesson_status(_lesson(project))["state"] == "done"
    tts.texts.clear()
    _render(project)
    assert tts.texts == []


def test_editing_one_paragraph_synthesizes_only_its_chunks(project, monkeypatch, fake_engine):
    tts = FakeTTS(monkeypatch, fake_engine)
    _render(project)
    tts.texts.clear()
    _edit_script(project, "Second paragraph of speech.", "A changed paragraph of speech.")
    _render(project)
    assert tts.texts == ["A changed paragraph of speech."]
    tts.texts.clear()
    _edit_script(project, "The second sentence follows", "The second sentence trails")  # one of two split chunks
    _render(project)
    assert len(tts.texts) == 1


def test_script_frontmatter_edit_neither_resynthesizes_nor_outdates(project, monkeypatch, fake_engine):
    tts = FakeTTS(monkeypatch, fake_engine)
    _render(project)
    tts.texts.clear()
    FEED_ONLY_CHANGES["script frontmatter"](project)
    assert lesson_status(_lesson(project))["state"] == "done"
    _render(project)
    assert tts.texts == []


def test_status_json_reports_the_work_a_render_would_do(project, monkeypatch, fake_engine):
    def status():
        res = runner.invoke(app, ["status", "--json"])
        assert res.exit_code == 0, res.output
        return json.loads(res.stdout)[0]

    n = len(plan(_lesson(project)).chunks)
    row = status()
    assert row["state"] == "needs-audio" and row["chunks_to_synthesize"] == n and row["reencode_only"] is False
    FakeTTS(monkeypatch, fake_engine)
    _render(project)
    row = status()
    assert row["state"] == "done" and row["chunks_to_synthesize"] is None and row["reencode_only"] is None
    _set("audio.loudness", -18)(project)  # plan changes, every chunk is cached
    row = status()
    assert row["state"] == "audio-outdated" and row["chunks_to_synthesize"] == 0 and row["reencode_only"] is True
    _edit_script(project, "Hello there.", "Hello again.")
    row = status()
    assert row["state"] == "audio-outdated" and row["chunks_to_synthesize"] == 1 and row["reencode_only"] is False
    text = runner.invoke(app, ["status"]).output
    assert "1 chunks to synthesize" in text


def test_status_uses_the_render_plan_chunk_keys(project, monkeypatch, fake_engine):
    FakeTTS(monkeypatch, fake_engine)
    _render(project)
    keys = {s.key for s in plan(_lesson(project)).chunks}
    assert {f.stem for f in chunk_cache_dir(project).glob("*.wav")} == keys
    assert {f.stem for f in chunk_cache_dir(project).glob("*.json")} == keys
    meta = json.loads((chunk_cache_dir(project) / f"{next(iter(keys))}.json").read_text())
    assert set(meta) == {"text", "wer", "clean_end"}


def test_edit_during_render_leaves_lesson_outdated(project, monkeypatch, fake_engine):
    tts = FakeTTS(monkeypatch, fake_engine)
    tts.on_call = lambda n: _edit_script(project, "Hello there.", "Hello again.") if n == 1 else None
    start = plan(_lesson(project))
    out = _render(project)
    assert out == audio_path(_lesson(project), start) and out.exists()  # stamped with the plan at the start
    assert lesson_status(_lesson(project))["state"] == "audio-outdated"


def test_voice_swap_during_render_stores_no_chunk_under_the_other_wav(project, monkeypatch, fake_engine):
    tts = FakeTTS(monkeypatch, fake_engine)
    wav = project / "voices" / "v1.wav"
    original = wav.read_bytes()
    start = plan(_lesson(project))
    tts.on_call = lambda n: wav.write_bytes(b"replaced-mid-render") if n == 1 else None
    _render(project)
    assert set(tts.ref_bytes) == {original}  # every synthesis heard the wav its key was computed from
    assert {f.stem for f in chunk_cache_dir(project).glob("*.wav")} == {s.key for s in start.chunks}
    assert lesson_status(_lesson(project))["state"] == "audio-outdated"


def test_chunks_are_never_rewritten_and_leave_no_temp_files(project, monkeypatch, fake_engine):
    FakeTTS(monkeypatch, fake_engine)
    _render(project)
    cache = chunk_cache_dir(project)
    snap = {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in cache.iterdir()}
    assert all(n.endswith((".wav", ".json")) for n in snap)
    _set("audio.loudness", -18)(project)
    _render(project)
    assert {f.name: (f.read_bytes(), f.stat().st_mtime_ns) for f in cache.iterdir()} == snap


def test_failed_synthesis_leaves_no_partial_chunk(project, monkeypatch, fake_engine):
    tts = FakeTTS(monkeypatch, fake_engine)

    def boom(n):
        if n == 2:
            raise RuntimeError("tts crashed")
    tts.on_call = boom
    with pytest.raises(RuntimeError, match="crashed"):
        _render(project)
    names = [f.name for f in chunk_cache_dir(project).iterdir()]
    assert sorted(names) == sorted(f"{k}.{ext}" for k in {f.split(".")[0] for f in names} for ext in ("wav", "json"))
    assert len(names) == 2  # the first chunk, complete
    assert episode_files(_lesson(project)) == []


def test_other_mp3s_deleted_only_after_a_successful_encode(project, monkeypatch, fake_engine):
    tts = FakeTTS(monkeypatch, fake_engine)
    lesson = _lesson(project)
    episodes = project / "episodes"
    episodes.mkdir()
    old = episodes / f"{lesson.key}.{'0' * 12}.mp3"
    other = episodes / f"other__lesson.{'1' * 12}.mp3"
    old.write_bytes(b"old")
    other.write_bytes(b"other lesson")
    (episodes / "stray.mp3").write_bytes(b"x")

    def failing(wav, out, *a, **k):
        raise RuntimeError("ffmpeg failed")
    monkeypatch.setattr(render_mod, "_encode", failing)
    with pytest.raises(RuntimeError, match="ffmpeg"):
        _render(project)
    assert old.exists()
    monkeypatch.setattr(render_mod, "_encode", tts.encode)
    new = _render(project)
    assert sorted(f.name for f in episodes.iterdir()) == sorted([new.name, other.name, "stray.mp3"])
    # the encoder wrote somewhere that can never be mistaken for one of the lesson's episodes
    assert tts.encoded_to and all(p.parent != episodes for p in tts.encoded_to)
    assert not (project / "build").exists()


def test_mp3_has_chapters_and_no_id3_text_tags(project, monkeypatch, fake_engine):
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("ffmpeg/ffprobe not installed")
    FakeTTS(monkeypatch, fake_engine, real_encode=True)
    out = _render(project)
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_chapters", "-show_format", "-of", "json", str(out)],
        capture_output=True, text=True, check=True).stdout)
    assert [c["tags"]["title"] for c in info["chapters"]] == ["Finding documents", "Scoring"]
    tags = {k.lower() for k in info["format"].get("tags", {})}
    assert not tags & {"title", "artist", "album", "genre", "track", "album_artist"}


# ---------- chunk edges ----------

def _cut_off():
    return np.sin(np.arange(12000) / 20).astype(np.float32) * 0.3  # stops while still voiced


def _first_chunk(project, monkeypatch, fake_engine, outcomes):
    """Render the first chunk; `outcomes[i]` = (raw audio, wer) for try i. Returns (log, seeds, wav, json)."""
    tts = FakeTTS(monkeypatch, fake_engine)
    seeds, wers = [], []

    def synth(text, ref_wav, ref_text, temperature, seed, language):
        seeds.append(seed)
        audio, wer = outcomes[len(seeds) - 1]
        wers.append(wer)
        return audio, 24000

    fake_engine.behavior = synth
    monkeypatch.setattr(render_mod, "word_error_rate", lambda a, b: wers[-1])
    lesson = _lesson(project)
    p = plan(lesson)
    step = p.chunks[0]
    tmp = project / "cache" / "tmp"
    tmp.mkdir(parents=True)
    ref = tmp / "ref.wav"
    ref.write_bytes(p.ref_bytes)
    cache = chunk_cache_dir(project)
    lines: list[str] = []
    out = render_mod.render_chunk(lesson, p, step, ref, cache, tmp, lines.append)
    del tts
    return lines, seeds, out, json.loads(out.with_suffix(".json").read_text())


def test_a_cut_off_ending_is_retried_with_the_next_seed(project, monkeypatch, fake_engine):
    lines, seeds, out, meta = _first_chunk(project, monkeypatch, fake_engine, [(_cut_off(), 0.0), (tone(), 0.0)])
    assert len(seeds) == 2 and seeds[1] == seeds[0] + 1
    assert meta["clean_end"] is True


def test_all_tries_cut_off_keeps_a_try_and_logs_it(project, monkeypatch, fake_engine):
    lines, seeds, out, meta = _first_chunk(project, monkeypatch, fake_engine, [(_cut_off(), 0.0)] * 3)
    assert len(seeds) == 3 and meta["clean_end"] is False
    assert any("cut off" in line and "keeping the best" in line for line in lines)
    samples, _ = render_mod.read_wav(out)
    assert abs(samples[-1]) < 0.003  # the fade still applies


def test_best_try_prefers_a_clean_ending_among_tries_that_meet_wer(project, monkeypatch, fake_engine):
    # try 0 over the WER limit but clean; try 1 meets WER but cut off; try 2 meets WER, cut off, lower WER
    lines, seeds, out, meta = _first_chunk(
        project, monkeypatch, fake_engine, [(tone(), 0.5), (_cut_off(), 0.1), (_cut_off(), 0.02)])
    assert meta["wer"] == 0.02 and meta["clean_end"] is False


def test_best_try_is_the_lowest_wer_when_none_meets_it(project, monkeypatch, fake_engine):
    lines, seeds, out, meta = _first_chunk(
        project, monkeypatch, fake_engine, [(tone(), 0.9), (_cut_off(), 0.4), (tone(), 0.6)])
    assert meta["wer"] == 0.4


def test_a_written_chunk_starts_and_ends_near_zero(project, monkeypatch, fake_engine):
    lines, seeds, out, meta = _first_chunk(project, monkeypatch, fake_engine, [(tone(), 0.0)])
    samples, _ = render_mod.read_wav(out)
    assert abs(samples[0]) < 0.003 and abs(samples[-1]) < 0.003


def test_assemble_is_in_plan_order_whatever_order_the_chunks_were_committed(project):
    import random

    from podcasts.audio import write_wav

    p = plan(_lesson(project))
    cache = chunk_cache_dir(project)
    sr = 8000
    keys = list(dict.fromkeys(s.key for s in p.chunks))
    amp = {k: 0.1 * (i + 1) for i, k in enumerate(keys)}
    length = {k: 1000 * (i + 1) for i, k in enumerate(keys)}  # every chunk has its own length and level
    order = keys[:]
    random.Random(3).shuffle(order)
    assert order != keys
    for k in order:  # committed out of plan order
        write_wav(cache / f"{k}.wav", np.full(length[k], amp[k], dtype=np.float32), sr)

    asm = render_mod.assemble(p, cache)

    expect, starts, t = [], [], 0.0
    for s in p.steps:
        if s.kind == "chapter":
            starts.append((s.title, t))
        elif s.kind == "pause":
            expect.append(np.zeros(int(sr * s.seconds), dtype=np.float32))
            t += s.seconds
        else:
            expect.append(np.full(length[s.key], amp[s.key], dtype=np.float32))
            t += length[s.key] / sr
    assert asm.sr == sr and [c[0] for c in asm.chapters] == [c[0] for c in starts]
    assert [c[1] for c in asm.chapters] == pytest.approx([c[1] for c in starts])
    assert asm.chapters[1][1] > asm.chapters[0][1] + 1.6  # the second chapter starts after pauses too
    assert asm.total == pytest.approx(t)
    np.testing.assert_allclose(asm.samples, np.concatenate(expect), atol=1e-3)
    assert render_mod.assemble(p, cache).chapters == asm.chapters  # pure: same inputs, same result
