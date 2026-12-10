"""Batch rounds: length-sorted batches of one lesson, retries in later rounds, re-filter after the lock,
atomic scripts. Fake engine and fake Whisper only."""

from __future__ import annotations

import types
from pathlib import Path

import pytest
from typer.testing import CliRunner

from audio_helpers import tone
from podcasts import jobs, scriptgen
from podcasts import render as render_mod
from podcasts.cli import app
from podcasts.plan import plan
from podcasts.project import Lesson, lesson_status
from test_engines import _use_fake_render
from test_render_plan import _edit_cfg, _lesson, project  # noqa: F401

runner = CliRunner()
WORDS = ["alpha", "bravo", "charlie", "delta", "echo", "foxtrot", "golf", "hotel", "india", "juliet"]
# ten paragraphs, lengths deliberately not in order
PARAS = [" ".join([w] * n) + "." for w, n in zip(WORDS, [7, 2, 9, 4, 10, 1, 6, 3, 8, 5])]


def _ten_chunks(project, max_batch):
    (project / "lessons" / "es" / "01-a.script.md").write_text("## Only\n\n" + "\n\n".join(PARAS) + "\n")
    _edit_cfg(project, lambda cfg: cfg["tts"].update(max_batch=max_batch, max_chunk_chars=2000))


def test_ten_chunks_go_through_in_length_sorted_batches_of_one_lesson(project, monkeypatch, fake_engine):
    _use_fake_render(monkeypatch)
    _ten_chunks(project, 4)
    fake_engine.behavior = lambda *a: (tone(12000), 24000)
    render_mod.render_lesson(_lesson(project), log=lambda m: None)
    batches = [c["texts"] for c in fake_engine.calls]
    assert [len(b) for b in batches] == [4, 4, 2]
    flat = [t for b in batches for t in b]
    assert flat == sorted(flat, key=len) and sorted(flat) == sorted(PARAS)  # all of this lesson, shortest first


def test_a_failing_chunk_is_retried_in_later_rounds_up_to_retries_then_the_best_try_is_kept(
        project, monkeypatch, fake_engine):
    _use_fake_render(monkeypatch)
    _ten_chunks(project, 4)
    bad = PARAS[0]
    wers = {bad: [0.9, 0.5, 0.7]}      # every try fails; the second is the best
    seen = {}
    fake_engine.behavior = lambda *a: (tone(12000), 24000)

    def wer(text, heard):
        if text != bad:
            return 0.0
        seen["n"] = seen.get("n", 0) + 1
        return wers[bad][seen["n"] - 1]

    monkeypatch.setattr(render_mod, "word_error_rate", wer)
    render_mod.render_lesson(_lesson(project), log=lambda m: None)
    rounds = [c for c in fake_engine.calls if bad in c["texts"]]
    assert len(rounds) == 3                                    # check.retries is 2: three tries in all
    assert [c["texts"] for c in fake_engine.calls[3:]] == [[bad], [bad]]  # later rounds hold only the failed chunk
    meta = [m for m in (project / "cache" / "chunks").glob("*.json") if bad in m.read_text()]
    assert len(meta) == 1 and '"wer": 0.5' in meta[0].read_text()


def test_a_lesson_that_became_done_while_waiting_is_not_rendered_again(project, monkeypatch, fake_engine):
    _use_fake_render(monkeypatch)
    monkeypatch.setenv("PODCAST_NO_AWAKE", "1")
    fake_engine.behavior = lambda *a: (tone(12000), 24000)
    encoded = []
    monkeypatch.setattr(render_mod, "_encode", lambda wav, out, *a, **k: (encoded.append(out), out.write_bytes(b"mp3")))
    real_acquire = jobs.acquire

    def acquire_after_a_rival_rendered(keys, **kw):
        real_acquire(keys, **kw)  # the lock is ours now; the render that held it meanwhile finished this lesson
        jobs.release()
        render_mod.render_lesson(_lesson(project), log=lambda m: None)
        real_acquire(keys, **kw)

    monkeypatch.setattr(jobs, "acquire", acquire_after_a_rival_rendered)
    assert lesson_status(_lesson(project))["state"] != "done"
    res = runner.invoke(app, ["render", str(project / "lessons" / "es" / "01-a.md")])
    assert res.exit_code == 0, res.output
    n_calls, n_encoded = len(fake_engine.calls), len(encoded)
    assert n_encoded == 1                       # only the rival's encode
    assert n_calls == len(plan(_lesson(project)).chunks)  # only the rival's synthesis
    assert "up to date" in res.output


BODY = "## One\n\nFirst spoken paragraph.\n"


def test_a_crash_while_writing_a_script_leaves_no_partial_script(project, monkeypatch):
    lesson = _lesson(project)
    lesson.script_path.unlink()
    monkeypatch.setattr(scriptgen.shutil, "which", lambda name: "/fake/claude")
    monkeypatch.setattr(scriptgen.subprocess, "run",
                        lambda cmd, input=None, **kw: types.SimpleNamespace(returncode=0, stdout=BODY, stderr=""))
    real_write = Path.write_text

    def crashing_write(self, data, *a, **k):
        real_write(self, data[: len(data) // 2], *a, **k)  # half the file reaches disk, then the process dies
        raise OSError("killed")

    monkeypatch.setattr(Path, "write_text", crashing_write)
    with pytest.raises(OSError):
        scriptgen.generate_script(lesson, log=lambda m: None)
    monkeypatch.setattr(Path, "write_text", real_write)
    assert not lesson.script_path.exists()  # nothing under the real name: the lesson still has no script
    assert lesson_status(Lesson.load(lesson.notes))["state"] != "done"
    scriptgen.generate_script(Lesson.load(lesson.notes), log=lambda m: None)  # and a rerun writes it whole
    assert "First spoken paragraph." in lesson.script_path.read_text()
