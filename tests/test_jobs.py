"""The one machine-wide render: flock, JSONL progress, cancel of the process group. TTS is mocked."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from test_machine_interface import LESSON, SCRIPT, _mock_models, project, runner  # noqa: F401

from podcasts import jobs as jobs_mod
from podcasts.cli import app
from podcasts.plan import chunk_cache_dir

FAKE = str(Path(__file__).parent / "fake_podcast.py")


def _lesson(project, name="01-a"):
    path = project / "lessons" / "s" / f"{name}.md"
    path.write_text(LESSON.replace("id: s-01-a", f"id: s-{name}"))
    path.with_name(f"{name}.script.md").write_text(SCRIPT)
    return path


def _env(sleep, **extra):
    env = {**os.environ, "PODCAST_FAKE_SLEEP": sleep, "PODCAST_NO_AWAKE": "1", **extra}
    env.pop("PODCAST_RENDER_INLINE")  # real renders: the command moves itself into its own session
    return env


def _spawn(project, lesson, sleep="0", **extra):
    return subprocess.Popen([sys.executable, FAKE, "render", str(lesson), *extra.pop("args", [])], cwd=project,
                            env=_env(sleep, **extra), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _run(project, *args, sleep="0"):
    return subprocess.run([sys.executable, FAKE, *args], cwd=project, env=_env(sleep),
                          capture_output=True, text=True, timeout=60)


def _wait(cond, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if (v := cond()):
            return v
        time.sleep(0.02)
    raise AssertionError("timed out")


def _job():
    res = runner.invoke(app, ["jobs", "--json"])
    assert res.exit_code == 0, res.output
    rows = json.loads(res.stdout)
    return rows[0] if rows else None


def _running(done=1):
    return _wait(lambda: (j := _job()) and j["state"] == "running" and j["done"] >= done and j)


def _alive(pid):
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def test_render_writes_jsonl_log_and_reports_done(project, monkeypatch, fake_engine):
    lesson = _lesson(project)
    _mock_models(monkeypatch, fake_engine)
    assert runner.invoke(app, ["render", str(lesson), "--force"]).exit_code == 0
    lines = (project / "cache" / "render.log").read_text().splitlines()
    events = [json.loads(ln) for ln in lines]
    assert events[0]["event"] == "render_start" and events[0]["lessons"] == ["s-01-a"]
    assert [e["event"] for e in events if e["event"] != "log"][-3:] == ["encoding", "lesson_done", "render_end"]
    assert any(e["event"] == "chunk" and e["index"] == 3 for e in events)
    j = _job()
    assert set(j) == {"id", "pid", "state", "lessons", "lesson", "done", "total", "section", "started", "updated",
                      "lessons_done", "error", "eta_seconds", "log", "log_tail"}
    assert j["state"] == "done" and j["pid"] == os.getpid() and j["lessons"] == ["s-01-a"]
    assert j["done"] == 3 == j["total"] and j["section"] == "encoding" and j["eta_seconds"] is None
    assert j["log_tail"] and "chunk 3/3 [Two]" in " ".join(j["log_tail"])
    assert jobs_mod.holder() is None  # released at the end


def test_no_render_no_job(project):
    res = runner.invoke(app, ["jobs", "--json"])
    assert res.exit_code == 0 and json.loads(res.stdout) == []


def test_second_render_is_refused_naming_the_running_lessons(project):
    a, b = _lesson(project, "01-a"), _lesson(project, "02-b")
    proc = _spawn(project, a, "0.3")
    job = _running()
    again = _run(project, "render", str(b))
    assert again.returncode == 1 and "render running: s-01-a" in again.stderr
    assert (project / "cache" / "render.log").read_text().count("render_start") == 1  # the refused one wrote nothing
    assert _job()["pid"] == job["pid"]
    os.killpg(job["pid"], signal.SIGKILL)
    proc.wait(timeout=10)


def test_kill_9_releases_the_lock_keeps_chunks_and_restart_synthesizes_the_rest(project):
    lesson = _lesson(project)
    proc = _spawn(project, lesson, "0.4")
    job = _running(done=2)
    os.kill(job["pid"], signal.SIGKILL)  # the worker, not the command that started it
    proc.wait(timeout=10)
    _wait(lambda: jobs_mod.holder() is None)
    kept = sorted(chunk_cache_dir(project).glob("*.wav"))
    assert 2 <= len(kept) < 3
    j = _job()
    assert j["state"] == "failed" and "died" in j["error"]
    res = _run(project, "render", str(lesson))  # restart: fake TTS is fast now
    assert res.returncode == 0, res.stderr
    log = [json.loads(ln) for ln in (project / "cache" / "render.log").read_text().splitlines()]
    chunks = [e for e in log if e["event"] == "chunk"]
    assert [c["cached"] for c in chunks] == [True] * len(kept) + [False] * (3 - len(kept))


def test_cancel_signals_the_process_group_including_children(project, tmp_path):
    lesson = _lesson(project)
    childfile = tmp_path / "child.pid"
    proc = _spawn(project, lesson, "0.6", PODCAST_FAKE_CHILD=str(childfile))
    job = _running(done=1)
    child = int(_wait(lambda: childfile.exists() and childfile.read_text()))
    assert _alive(child) and os.getpgid(child) == job["pid"] == os.getpgid(job["pid"])
    res = runner.invoke(app, ["cancel"])
    assert res.exit_code == 0 and "cancelled" in res.stdout
    proc.wait(timeout=10)
    _wait(lambda: not _alive(child), 5)
    assert jobs_mod.holder() is None
    assert _job()["state"] == "cancelled"


def test_cancel_with_no_render_does_nothing(project, monkeypatch):
    sent = []
    monkeypatch.setattr(os, "killpg", lambda *a: sent.append(a))
    monkeypatch.setattr(os, "kill", lambda *a: sent.append(a))
    res = runner.invoke(app, ["cancel"])
    assert res.exit_code == 1 and sent == []
    # a stale record in the lock file of a dead render is not enough
    jobs_mod.lock_path().write_text(json.dumps({"pid": os.getpid(), "lessons": ["x"]}))
    assert runner.invoke(app, ["cancel"]).exit_code == 1 and sent == []


def test_progress_of_the_running_render_survives_an_edit_mid_render(project):
    lesson = _lesson(project)
    proc = _spawn(project, lesson, "0.4")
    before = _running(done=1)
    lesson.write_text(lesson.read_text().replace("Some notes", "Edited notes"))
    lesson.with_name("01-a.script.md").write_text(SCRIPT + "\nFourth chunk.\n")
    after = _job()
    assert after["state"] == "running" and after["total"] == before["total"] == 3
    assert after["done"] >= before["done"] and after["lesson"] == "s-01-a"
    os.killpg(after["pid"], signal.SIGKILL)
    proc.wait(timeout=10)


def test_render_survives_closed_pipes(project):
    lesson = _lesson(project)
    proc = _spawn(project, lesson, "0.2", args=["--progress-json"])
    _running()
    proc.stdout.close()  # the viewer goes away, e.g. the TUI quits
    proc.stderr.close()
    assert proc.wait(timeout=30) == 0
    assert _job()["state"] == "done"


def test_render_survives_sighup(project):
    lesson = _lesson(project)
    proc = _spawn(project, lesson, "0.2")
    _running()
    proc.send_signal(signal.SIGHUP)  # the terminal closes
    assert proc.wait(timeout=30) == 0
    assert _job()["state"] == "done"


def _write_log(project, events):
    path = project / "cache" / "render.log"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(e) + "\n" for e in events))


def _start(t=0.0, lesson="s-a", total=10, lessons=("s-a",)):
    return [{"event": "render_start", "t": t, "pid": 1, "lessons": list(lessons)},
            {"event": "lesson_start", "t": t, "lesson": lesson, "total_chunks": total}]


def _chunk(t, index, committed, cached=False, lesson="s-a", total=10):
    return {"event": "chunk", "t": t, "lesson": lesson, "index": index, "committed": committed, "total": total,
            "cached": cached, "section": "S"}


def _log_line(t):
    return {"event": "log", "t": t, "message": "x"}


def test_done_counts_committed_chunks_and_never_decreases_out_of_order(project):
    jobs_mod.acquire(["s-a"])
    try:
        # positions finish 3, 1, 5, 2: the position of the latest chunk goes down, the committed count never does
        order = [(3, 1), (1, 2), (5, 3), (2, 4)]
        seen = []
        for i in range(1, len(order) + 1):
            _write_log(project, _start() + [_chunk(float(k + 1), idx, com) for k, (idx, com) in enumerate(order[:i])])
            seen.append(jobs_mod.current_job(project)["done"])
        assert seen == [1, 2, 3, 4]
    finally:
        jobs_mod.release()


def test_eta_comes_from_the_wall_clock_rate_of_computed_chunks(project):
    jobs_mod.acquire(["s-a"])
    try:
        # 1 cached chunk, then 2 computed ones that took 10 s and 20 s of wall clock each with log lines between
        _write_log(project, _start(0.0) + [
            _log_line(0.5), _chunk(1.0, 1, 1, cached=True),
            _log_line(1.1), _log_line(5.0), _chunk(11.0, 2, 2),
            _log_line(11.1), _log_line(30.0), _chunk(31.0, 3, 3)])
        j = jobs_mod.current_job(project)
        assert j["done"] == 3 and j["eta_seconds"] == 7 * 15  # (31 - 1) s / 2 chunks, 7 chunks left
    finally:
        jobs_mod.release()


def test_eta_is_unknown_until_a_chunk_was_computed(project):
    jobs_mod.acquire(["s-a"])
    try:
        _write_log(project, _start(0.0) + [_chunk(1.0, 1, 1, cached=True)])
        assert jobs_mod.current_job(project)["eta_seconds"] is None
    finally:
        jobs_mod.release()


def test_a_render_ending_between_the_checks_is_not_reported_as_died(project, monkeypatch):
    jobs_mod.acquire(["s-a"])
    _write_log(project, _start() + [_chunk(1.0, 1, 1)])
    real_read = jobs_mod._read_log

    def read_then_end(root):  # the render finishes right after the log was read
        events = real_read(root)
        _write_log(project, _start() + [_chunk(1.0, 1, 1), {"event": "render_end", "t": 2.0, "state": "done"}])
        jobs_mod.release()
        return events

    monkeypatch.setattr(jobs_mod, "_read_log", read_then_end)
    j = jobs_mod.current_job(project)
    assert j["state"] != "failed" and j["error"] is None
    monkeypatch.undo()
    assert jobs_mod.current_job(project)["state"] == "done"


def test_cache_tmp_is_emptied_when_the_render_takes_the_lock(project, monkeypatch, fake_engine):
    lesson = _lesson(project)
    _mock_models(monkeypatch, fake_engine)
    stale = project / "cache" / "tmp"
    stale.mkdir(parents=True)
    (stale / "old.try0.wav").write_bytes(b"x")
    (stale / "sub").mkdir()
    (stale / "sub" / "f").write_bytes(b"x")
    seen = []
    real_synth = fake_engine.behavior

    def spy(*a, **k):
        seen.append(sorted(f.name for f in stale.iterdir()))
        return real_synth(*a, **k)

    fake_engine.behavior = spy
    assert runner.invoke(app, ["render", str(lesson), "--force"]).exit_code == 0
    assert seen and all("old.try0.wav" not in names and "sub" not in names for names in seen)


def test_same_file_name_in_two_series_is_told_apart_by_id(project, monkeypatch, fake_engine):
    a = _lesson(project, "01-a")
    other = project / "lessons" / "t"
    other.mkdir()
    b = other / "01-a.md"
    b.write_text(LESSON.replace("id: s-01-a", "id: t-01-a").replace("series: S", "series: T"))
    b.with_name("01-a.script.md").write_text(SCRIPT)
    _mock_models(monkeypatch, fake_engine)
    assert runner.invoke(app, ["render", str(a), str(b), "--force"]).exit_code == 0
    events = [json.loads(ln) for ln in (project / "cache" / "render.log").read_text().splitlines()]
    assert events[0]["lessons"] == ["s-01-a", "t-01-a"]
    assert {e["lesson"] for e in events if e["event"] == "chunk"} == {"s-01-a", "t-01-a"}
