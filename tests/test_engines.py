"""The engine interface, the qwen3-mlx adapter (against a fake model object) and the engine identity."""

from __future__ import annotations

import inspect
import json
import tomllib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from typer.testing import CliRunner

from audio_helpers import tone
from engine_helpers import FakeEngine
from podcasts import engines, jobs
from podcasts import render as render_mod
from podcasts.cli import app
from podcasts.engines import EngineUnavailable, Result, Settings, Voice, qwen3_mlx
from podcasts.plan import chunk_key, plan
from test_render_plan import REPO, _edit_cfg, _lesson, project  # noqa: F401

runner = CliRunner()


def _use_fake_render(monkeypatch):
    monkeypatch.setattr(render_mod, "transcribe", lambda path, model_id=None: "x")
    monkeypatch.setattr(render_mod, "word_error_rate", lambda a, b: 0.0)
    monkeypatch.setattr(render_mod, "_encode", lambda wav, out, *a, **k: out.write_bytes(b"mp3"))


# ---------- registry ----------

def test_tts_engine_selects_the_registered_engine(project, monkeypatch, fake_engine):
    other = FakeEngine("other-engine")
    other.behavior = lambda text, *a: (tone(12000), 24000)
    monkeypatch.setitem(engines.ENGINES, "other", lambda tts: other)
    _edit_cfg(project, lambda cfg: cfg["tts"].update(engine="other"))
    _use_fake_render(monkeypatch)
    out = render_mod.render_lesson(_lesson(project), log=lambda m: None)
    assert out.exists()
    assert other.calls and not fake_engine.calls  # the default engine was never asked
    assert plan(_lesson(project)).engine_identity.startswith("other-engine")


def test_unknown_engine_is_a_problem_not_a_traceback(project):
    _edit_cfg(project, lambda cfg: cfg["tts"].update(engine="nope"))
    res = runner.invoke(app, ["check", "--json"])
    assert res.exit_code == 1 and "tts.engine 'nope' is unknown" in res.stdout
    assert res.exception is None or isinstance(res.exception, SystemExit)


# ---------- chunk key and identity ----------

def test_chunk_keys_follow_the_engine_identity(project, fake_engine):
    before = [s.key for s in plan(_lesson(project)).chunks]
    fake_engine._identity = "fake-engine-2"
    assert [s.key for s in plan(_lesson(project)).chunks] != before


def _model_folder(root: Path) -> Path:
    folder = root / "model"
    (folder / "speech_tokenizer").mkdir(parents=True)
    for name in ("config.json", "generation_config.json", "model.safetensors", "model.safetensors.index.json",
                 "speech_tokenizer/config.json", "speech_tokenizer/model.safetensors"):
        (folder / name).write_text(f"original {name}")
    (folder / "README.md").write_text("readme")
    return folder


HASHED = ["config.json", "generation_config.json", "model.safetensors", "model.safetensors.index.json",
          "speech_tokenizer/config.json", "speech_tokenizer/model.safetensors"]


@pytest.mark.parametrize("name", HASHED)
def test_identity_changes_with_each_hashed_model_file(tmp_path, name):
    folder = _model_folder(tmp_path)
    engine = qwen3_mlx.Qwen3MlxEngine(str(folder))
    before = engine.identity()
    (folder / name).write_text("changed")
    assert engine.identity() != before


def test_identity_ignores_unrelated_files(tmp_path):
    folder = _model_folder(tmp_path)
    engine = qwen3_mlx.Qwen3MlxEngine(str(folder))
    before = engine.identity()
    (folder / "README.md").write_text("a different readme")
    (folder / "vocab.json").write_text("{}")
    assert engine.identity() == before


def test_identity_changes_with_library_version_and_generation_rule(tmp_path, monkeypatch):
    engine = qwen3_mlx.Qwen3MlxEngine(str(_model_folder(tmp_path)))
    before = engine.identity()
    monkeypatch.setattr(qwen3_mlx, "library_version", lambda: "9.9.9")
    assert engine.identity() != before
    monkeypatch.undo()
    monkeypatch.setattr(qwen3_mlx, "GENERATION_RULE", qwen3_mlx.GENERATION_RULE + "x")
    assert engine.identity() != before


def test_identity_uses_the_blob_name_of_a_hub_snapshot_file(tmp_path):
    folder = _model_folder(tmp_path)
    blobs = tmp_path / "blobs"
    blobs.mkdir()
    (blobs / "abc123").write_text("weights")
    (folder / "model.safetensors").unlink()
    (folder / "model.safetensors").symlink_to(blobs / "abc123")
    assert "model.safetensors=abc123" in qwen3_mlx.Qwen3MlxEngine(str(folder)).identity()


def test_identity_of_an_incomplete_or_missing_model_is_unavailable(tmp_path, monkeypatch):
    folder = _model_folder(tmp_path)
    (folder / "generation_config.json").unlink()
    with pytest.raises(EngineUnavailable, match="download-model"):
        qwen3_mlx.Qwen3MlxEngine(str(folder)).identity()

    def not_there(*a, **k):
        raise OSError("not cached")
    monkeypatch.setattr(qwen3_mlx, "snapshot_download", not_there)
    with pytest.raises(EngineUnavailable, match="not downloaded"):
        qwen3_mlx.Qwen3MlxEngine("org/model").identity()


def test_status_and_check_work_without_a_downloaded_model(project, monkeypatch):
    monkeypatch.setitem(engines.ENGINES, engines.DEFAULT_ENGINE, engines._qwen3_mlx)  # the real adapter

    def not_there(*a, **k):
        raise OSError("not cached")
    monkeypatch.setattr(qwen3_mlx, "snapshot_download", not_there)
    st = runner.invoke(app, ["status", "--json"])
    assert st.exit_code == 0, st.output
    row = json.loads(st.stdout)[0]
    assert any("not downloaded" in p for p in row["problems"])
    ck = runner.invoke(app, ["check", "--json"])
    assert ck.exit_code == 1 and "podcast download-model" in ck.stdout
    assert ck.exception is None or isinstance(ck.exception, SystemExit)


def test_download_model_runs_the_engine_download(project, fake_engine):
    res = runner.invoke(app, ["download-model"])
    assert res.exit_code == 0, res.output
    assert fake_engine.downloaded == 1


def test_mlx_audio_is_pinned_exactly():
    deps = tomllib.loads((REPO / "pyproject.toml").read_text())["project"]["dependencies"]
    assert f"mlx-audio=={qwen3_mlx.library_version()}" in deps


# ---------- the adapter, against a fake model object ----------

class FakeTokenizer:
    def __init__(self):
        self.lengths_outside_batch_generate: list[int] = []

    def encode(self, text):
        return list(range(len(text.split())))  # one token per word


class FakeModel:
    """Mirrors the library's batch_generate: each row is capped at max(75, 6 x text tokens)."""

    def __init__(self):
        self.tokenizer = FakeTokenizer()
        self.calls: list[dict] = []
        self.prepared_lengths: list[int] = []

    def _prepare(self, texts):
        self.prepared_lengths += [len(self.tokenizer.encode(t)) for t in texts]  # text encoding: never scaled

    def batch_generate(self, texts, ref_audio=None, ref_text=None, temperature=None, lang_code="auto",
                       max_tokens=None, verbose=False, **kw):
        self.calls.append(dict(texts=list(texts), ref_audio=ref_audio, ref_text=ref_text,
                               temperature=temperature, lang_code=lang_code, max_tokens=max_tokens))
        self._prepare(texts)
        caps = [min(max_tokens, max(75, len(self.tokenizer.encode(t)) * 6)) for t in texts]
        for i in reversed(range(len(texts))):  # out of order on purpose: results carry sequence_idx
            wanted = 1000 if "SLOW" in texts[i] else 200 if "MID" in texts[i] else 10  # a slow take wants more tokens than the cap allows
            yield SimpleNamespace(audio=np.full(100 + i, 0.1, dtype=np.float32), sequence_idx=i,
                                  sample_rate=24000, token_count=min(wanted, caps[i]))


@pytest.fixture
def model(monkeypatch):
    m = FakeModel()
    qwen3_mlx._model.cache_clear()
    monkeypatch.setattr(qwen3_mlx, "_load", lambda path: m)
    monkeypatch.setattr(qwen3_mlx, "_seed", lambda seed: None)
    monkeypatch.setattr(qwen3_mlx.Qwen3MlxEngine, "snapshot", lambda self: Path("/model"))
    yield m
    qwen3_mlx._model.cache_clear()


VOICE = Voice(Path("/v/ref.wav"), "Reference text.")


@pytest.mark.parametrize("n", [1, 3])
def test_adapter_uses_batch_generate_for_every_batch_size(model, n):
    texts = [f"text {i}" for i in range(n)]
    res = qwen3_mlx.Qwen3MlxEngine("m").synthesize(texts, VOICE, Settings(0.8, 7, "English"))
    assert len(model.calls) == 1
    call = model.calls[0]
    assert call["texts"] == texts and call["ref_audio"] == "/v/ref.wav" and call["ref_text"] == "Reference text."
    assert call["temperature"] == 0.8 and call["lang_code"] == "English"
    assert [len(r.audio) for r in res] == [100 + i for i in range(n)]  # in text order
    assert all(r.sample_rate == 24000 and not r.hit_cap for r in res)


def test_adapter_reports_the_item_that_reached_the_token_cap(model):
    texts = ["fine", "a SLOW one", "fine too"]
    res = qwen3_mlx.Qwen3MlxEngine("m").synthesize(texts, VOICE, Settings(0.8, 7, "English"))
    assert [r.hit_cap for r in res] == [False, True, False]


def test_adapter_raises_the_cap_the_library_applies(model):
    engine = qwen3_mlx.Qwen3MlxEngine("m")
    text = "MID " * 20  # 20 tokens: cap 120 at factor 1, 240 at factor 2; the take wants 200
    assert engine.synthesize([text], VOICE, Settings(0.8, 7, "English"))[0].hit_cap
    model.prepared_lengths.clear()
    raised = engine.synthesize([text], VOICE, Settings(0.8, 7, "English", cap_factor=2))
    assert not raised[0].hit_cap
    assert model.prepared_lengths == [20]  # the prompt saw the real token count
    assert isinstance(model.tokenizer, FakeTokenizer)  # the real tokenizer is back afterwards


def test_pinned_library_still_computes_its_row_cap_from_encode_lengths():
    pytest.importorskip("mlx_audio")
    from mlx_audio.tts.models.qwen3_tts.qwen3_tts import Model

    src = inspect.getsource(Model.batch_generate)
    assert "max(75, len(self.tokenizer.encode(text)) * 6)" in src  # what _CapTokenizer relies on


def test_adapter_loads_the_model_from_the_local_snapshot_only(monkeypatch):
    seen = {}

    def fake_snapshot_download(repo, **kw):
        seen.update(repo=repo, **kw)
        return "/local/snapshot"
    loaded = []
    qwen3_mlx._model.cache_clear()
    monkeypatch.setattr(qwen3_mlx, "snapshot_download", fake_snapshot_download)
    monkeypatch.setattr(qwen3_mlx, "_load", lambda path: loaded.append(path) or FakeModel())
    monkeypatch.setattr(qwen3_mlx, "_seed", lambda seed: None)
    qwen3_mlx.Qwen3MlxEngine("org/model").synthesize(["hi"], VOICE, Settings(0.8, 7, "English"))
    qwen3_mlx._model.cache_clear()
    assert seen == {"repo": "org/model", "local_files_only": True}
    assert loaded == ["/local/snapshot"]  # a folder, never the hub id: nothing to download on load


# ---------- render treats a cap hit as a failed try ----------

def _render_first_chunk(project, fake_engine, results):
    """Render the first chunk; `results[i]` is the Result of try i. Returns (log lines, calls, json meta)."""
    it = iter(results)
    fake_engine.behavior = lambda *a: next(it)
    lesson = _lesson(project)
    p = plan(lesson)
    tmp = project / "cache" / "tmp"
    tmp.mkdir(parents=True)
    ref = tmp / "ref.wav"
    ref.write_bytes(p.ref_bytes)
    lines: list[str] = []
    out = render_mod.render_chunk(lesson, p, p.chunks[0], ref, project / "cache" / "chunks", tmp, lines.append)
    return lines, fake_engine.calls, json.loads(out.with_suffix(".json").read_text())


def test_a_cap_hit_is_a_failed_try_retried_with_a_raised_cap(project, monkeypatch, fake_engine):
    _use_fake_render(monkeypatch)
    lines, calls, meta = _render_first_chunk(
        project, fake_engine, [Result(tone(12000), 24000, hit_cap=True), Result(tone(12000), 24000)])
    assert [c["settings"].cap_factor for c in calls] == [1, render_mod.CAP_RAISE]
    assert [c["settings"].seed for c in calls] == [calls[0]["settings"].seed + i for i in (0, 1)]
    assert meta["clean_end"] is True
    assert any("hit the token cap" in ln for ln in lines)


def test_every_try_hitting_the_cap_keeps_a_try_and_says_so(project, monkeypatch, fake_engine):
    _use_fake_render(monkeypatch)
    lines, calls, meta = _render_first_chunk(project, fake_engine, [Result(tone(12000), 24000, True)] * 3)
    assert len(calls) == 3 and [c["settings"].cap_factor for c in calls] == [1, 2, 4]
    assert meta["clean_end"] is False
    assert any("still ends cut off" in ln for ln in lines)


# ---------- preview ----------

def test_preview_key_is_the_chunk_key_and_it_refuses_while_a_render_runs(project, fake_engine):
    fake_engine.behavior = lambda *a: (tone(24000), 24000)
    jobs.acquire(["es-01-a"])
    try:
        res = runner.invoke(app, ["preview", "v1", "--text", "Hello there."])
        assert res.exit_code == 1 and "render is running" in res.output and "es-01-a" in res.output
        assert fake_engine.calls == []
    finally:
        jobs.release()
    res = runner.invoke(app, ["preview", "v1", "--text", "Hello there."])
    assert res.exit_code == 0, res.output
    key = chunk_key(fake_engine.identity(), b"wav-one", "Reference text.", "Hello there.", 0.8, 7, "English")
    assert Path(res.stdout.strip()).name == f"v1-{key[:12]}.wav"
    assert jobs.holder() is None  # the preview let go of the lock


def test_preview_refuses_at_once_behind_a_waiter_and_does_not_queue(project, fake_engine):
    import fcntl
    import os

    fake_engine.behavior = lambda *a: (tone(24000), 24000)
    qdir = jobs.queue_dir()
    qdir.mkdir(parents=True, exist_ok=True)
    with open(qdir / f"1-{os.getpid()}.json", "w") as reg:  # a live waiter: its file is flocked
        fcntl.flock(reg, fcntl.LOCK_EX)
        reg.write(json.dumps({"pid": os.getpid(), "lessons": ["es-09-w"]}))
        reg.flush()
        assert jobs.holder() is None  # the lock itself is free
        res = runner.invoke(app, ["preview", "v1", "--text", "Hello there."])
        assert res.exit_code == 1 and "render is running" in res.output and "es-09-w" in res.output
        assert fake_engine.calls == [] and jobs.holder() is None
        assert [p.name for p in qdir.glob("*")] == [f"1-{os.getpid()}.json"]  # the preview registered nothing
