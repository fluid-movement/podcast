"""podcast bench: one row per batch size from the lesson's first chunks, nothing in the chunk cache, refuses
while a render runs. Fake engine and fake Whisper only."""

from __future__ import annotations

from typer.testing import CliRunner

from audio_helpers import tone
from podcasts import jobs
from podcasts import render as render_mod
from podcasts.cli import app
from podcasts.engines import Result
from test_batch_render import PARAS, _ten_chunks
from test_engines import _use_fake_render
from test_render_plan import project  # noqa: F401

runner = CliRunner()


def _bench(project, monkeypatch, fake_engine, hit_cap_text=None):
    _use_fake_render(monkeypatch)
    _ten_chunks(project, 1)  # the configured max_batch is ignored by bench
    fake_engine.behavior = lambda text, *a: Result(tone(24000), 24000, hit_cap=text == hit_cap_text)
    return runner.invoke(app, ["bench", str(project / "lessons" / "es" / "01-a.md")])


def test_bench_prints_one_row_per_batch_size_and_writes_nothing_to_the_chunk_cache(project, monkeypatch, fake_engine):
    res = _bench(project, monkeypatch, fake_engine, hit_cap_text=PARAS[0])
    assert res.exit_code == 0, res.output
    rows = [ln.split() for ln in res.stdout.splitlines()[1:]]
    assert [r[0] for r in rows] == ["1", "2", "4", "8"]
    assert all(r[1] == "10" for r in rows)                       # ten chunks: fewer than 24, all of them
    assert all(float(r[2]) > 0 for r in rows)                    # audio per second of synthesis
    assert [r[6] for r in rows] == ["1", "1", "1", "1"]          # the one chunk that hit the token cap, each time
    assert all(r[7] == "0.000" for r in rows)                    # mean WER
    for name in ("batch", "audio/s", "synth s", "check s", "peak MB", "cap hits", "mean WER"):
        assert name in res.stdout.splitlines()[0]
    sizes = [len(c["texts"]) for c in fake_engine.calls]
    assert sizes == [1] * 10 + [2] * 5 + [4, 4, 2] + [8, 2]      # each setting batches by its own size, one try each
    assert not list((project / "cache" / "chunks").glob("*"))    # never the chunk cache
    assert not (project / "cache" / "tmp" / "bench").exists()    # and its own folder is gone
    assert jobs.holder() is None


def test_bench_takes_only_the_first_24_chunks(project, monkeypatch, fake_engine):
    _use_fake_render(monkeypatch)
    paras = [f"word{i} " * 3 + "end." for i in range(30)]
    (project / "lessons" / "es" / "01-a.script.md").write_text("## Only\n\n" + "\n\n".join(paras) + "\n")
    from test_render_plan import _edit_cfg
    _edit_cfg(project, lambda cfg: cfg["tts"].update(max_chunk_chars=2000))
    fake_engine.behavior = lambda *a: (tone(12000), 24000)
    rows = render_mod.bench_lesson(render_mod.Lesson.load(project / "lessons" / "es" / "01-a.md"))
    assert [r["chunks"] for r in rows] == [24] * 4


def test_bench_refuses_while_a_render_runs(project, monkeypatch, fake_engine):
    jobs.acquire(["es-01-a"])
    try:
        res = _bench(project, monkeypatch, fake_engine)
        assert res.exit_code == 1 and "render is running" in res.output and "es-01-a" in res.output
        assert fake_engine.calls == []
    finally:
        jobs.release()
