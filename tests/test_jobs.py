"""Render jobs: records, crash detection, cancel and the per-lesson lock, with TTS mocked."""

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

FAKE = str(Path(__file__).parent / "fake_podcast.py")


def _lesson(project, name="01-a"):
    path = project / "lessons" / "s" / f"{name}.md"
    path.write_text(LESSON.replace("id: s-01-a", f"id: s-{name}"))
    path.with_name(f"{name}.script.md").write_text(SCRIPT)
    return path


def _env(sleep):
    return {**os.environ, "PODCAST_FAKE_SLEEP": sleep, "PODCAST_NO_AWAKE": "1"}


def _spawn(project, lesson, sleep="0"):
    return subprocess.Popen([sys.executable, FAKE, "render", str(lesson)], cwd=project, env=_env(sleep),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)


def _run(project, *args, sleep="0"):
    return subprocess.run([sys.executable, FAKE, *args], cwd=project, env=_env(sleep),
                          capture_output=True, text=True)


def _wait(cond, timeout=20.0):
    end = time.time() + timeout
    while time.time() < end:
        if (v := cond()):
            return v
        time.sleep(0.05)
    raise AssertionError("timed out")


def _jobs():
    res = runner.invoke(app, ["jobs", "--json"])
    assert res.exit_code == 0, res.output
    return json.loads(res.stdout)


def _running_job():
    return _wait(lambda: next((j for j in _jobs() if j["state"] == "running" and j["done"] >= 1), None))


def test_render_records_job(project, monkeypatch):
    lesson = _lesson(project)
    _mock_models(monkeypatch)
    for extra in ([], ["--progress-json"]):
        res = runner.invoke(app, ["render", str(lesson), "--force", *extra])
        assert res.exit_code == 0, res.stderr
    rows = _jobs()
    assert len(rows) == 2 and all(j["state"] == "done" for j in rows)
    j = rows[0]
    assert j["pid"] == os.getpid() and j["lessons"] == ["01-a"] and j["done"] == 3 == j["total"]
    assert j["section"] == "encoding" and j["started"] and j["updated"] and j["eta_seconds"] is None
    d = project / "build" / "jobs"
    assert (d / f"{j['id']}.json").exists()
    log = (d / f"{j['id']}.log").read_text()
    assert "chunk 3/3 [Two]" in log and "done" in log
    assert j["log_tail"] and j["log_tail"][-1] == log.splitlines()[-1]
    assert rows[0]["id"] > rows[1]["id"]  # ids sort by start time
    assert not list((d / "locks").glob("*.lock"))


def test_progress_updates_per_chunk_and_crash_detection(project):
    lesson = _lesson(project)
    proc = _spawn(project, lesson, "0.6")
    job = _running_job()
    assert job["pid"] == proc.pid and job["total"] == 3 and job["section"] == "One"
    assert job["eta_seconds"] is not None and job["log_tail"]
    proc.kill()
    proc.wait()
    got = next(j for j in _jobs() if j["id"] == job["id"])
    assert got["state"] == "failed" and "died" in got["error"]
    # the dead job's lock does not block a new render
    assert _run(project, "render", str(lesson), "--force").returncode == 0


def test_cancel(project):
    lesson = _lesson(project)
    proc = _spawn(project, lesson, "0.6")
    job = _running_job()
    res = runner.invoke(app, ["cancel", job["id"]])
    assert res.exit_code == 0 and "cancelled" in res.stdout
    proc.wait(timeout=10)
    assert proc.returncode == 128 + signal.SIGTERM
    assert next(j for j in _jobs() if j["id"] == job["id"])["state"] == "cancelled"
    assert not list((project / "build" / "jobs" / "locks").glob("*.lock"))


def test_cancel_unknown_job(project):
    assert runner.invoke(app, ["cancel", "nope"]).exit_code == 1


def test_lesson_lock_and_parallel_lessons(project):
    a, b = _lesson(project, "01-a"), _lesson(project, "02-b")
    proc = _spawn(project, a, "0.5")
    job = _running_job()
    again = _run(project, "render", str(a), "--force")
    assert again.returncode != 0 and job["id"] in again.stderr
    other = _run(project, "render", str(b))
    assert other.returncode == 0, other.stderr
    runner.invoke(app, ["cancel", job["id"]])
    proc.wait(timeout=10)


def test_prune_old_finished_jobs(project, monkeypatch):
    lesson = _lesson(project)
    _mock_models(monkeypatch)
    assert runner.invoke(app, ["render", str(lesson)]).exit_code == 0
    (job,) = _jobs()
    rec = project / "build" / "jobs" / f"{job['id']}.json"
    data = json.loads(rec.read_text())
    data["updated"] = "2020-01-01T00:00:00+00:00"
    rec.write_text(json.dumps(data))
    assert _jobs() == []
    assert not rec.exists() and not rec.with_suffix(".log").exists()


def test_stale_lock_taken_over(project):
    lesson = _lesson(project)
    locks = project / "build" / "jobs" / "locks"
    locks.mkdir(parents=True)
    (locks / "lessons__s__01-a.md.lock").write_text(json.dumps({"job": "old", "pid": 2**22 + 12345}))
    assert not jobs_mod.is_alive(2**22 + 12345)
    assert _run(project, "render", str(lesson)).returncode == 0


@pytest.mark.parametrize("extra", [[], ["--progress-json"]])
def test_render_survives_closed_pipes(project, extra):
    lesson = _lesson(project)
    proc = subprocess.Popen([sys.executable, FAKE, "render", str(lesson), *extra], cwd=project, env=_env("0.3"),
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    job = _running_job()
    proc.stdout.close()  # the viewer goes away, e.g. the TUI quits
    proc.stderr.close()
    assert proc.wait(timeout=30) == 0
    final = next(j for j in _jobs() if j["id"] == job["id"])
    assert final["state"] == "done", final


def test_render_survives_sighup(project):
    lesson = _lesson(project)
    proc = _spawn(project, lesson, sleep="0.3")
    _running_job()
    proc.send_signal(signal.SIGHUP)  # the terminal closes
    assert proc.wait(timeout=30) == 0
