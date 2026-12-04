"""Render job records in <build_dir>/jobs: progress, crash detection, per-lesson locks, pruning."""

from __future__ import annotations

import json
import os
import secrets
import signal
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

from .project import CONFIG_NAME

PRUNE_AFTER = 3 * 24 * 3600  # finished records older than this are deleted
FINISHED = ("done", "failed", "cancelled")
LOG_TAIL = 5


def jobs_dir(root: Path) -> Path:
    try:
        build = (yaml.safe_load((root / CONFIG_NAME).read_text()) or {}).get("build_dir", "build")
    except (OSError, yaml.YAMLError):
        build = "build"
    return root / build / "jobs"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _ts(iso: str | None) -> float:
    try:
        return datetime.fromisoformat(iso).timestamp() if iso else 0.0
    except ValueError:
        return 0.0


def _write_json(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, indent=2))
    os.replace(tmp, path)


def _read_json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text())
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def process_start(pid: int) -> str | None:
    """Start time of a process as `ps` prints it; together with the pid it identifies one process."""
    try:
        out = subprocess.run(["ps", "-o", "lstart=", "-p", str(pid)], capture_output=True, text=True).stdout
    except OSError:
        return None
    return out.strip() or None


def is_alive(pid: int, start: str | None = None) -> bool:
    """Is that process still running (and still the same one, if its start time is known)?"""
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        pass
    now = process_start(pid)
    if now is None:
        return False
    return start is None or now == start


def _lesson_key(lesson) -> str:
    return str(lesson.notes.resolve().relative_to(lesson.root.resolve())).replace(os.sep, "__")


class LessonBusy(RuntimeError):
    def __init__(self, lesson: str, job_id: str):
        super().__init__(f"{lesson} is already being rendered by job {job_id}")
        self.lesson, self.job_id = lesson, job_id


class Job:
    """The record of one render process; every update rewrites <id>.json atomically."""

    def __init__(self, root: Path, lessons: list):
        self.dir = jobs_dir(root)
        self.dir.mkdir(parents=True, exist_ok=True)
        prune(root)
        pid = os.getpid()
        self.id = f"{datetime.now(timezone.utc):%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"
        self.rec = {"id": self.id, "pid": pid, "pid_start": process_start(pid),
                    "lessons": [lesson.slug for lesson in lessons], "lesson": None, "done": 0, "total": 0,
                    "section": None, "started": _now(), "updated": _now(), "state": "running",
                    "lessons_done": 0, "live_chunks": 0, "live_seconds": 0.0, "error": None}
        self._locks: list[Path] = []
        self._acquire(lessons)
        self._last = time.time()
        self.log_path = self.dir / f"{self.id}.log"
        self._log = open(self.log_path, "a", buffering=1)
        self._save()

    def _acquire(self, lessons) -> None:
        """One lock file per lesson, created exclusively with its owner inside; stale locks are taken over."""
        locks = self.dir / "locks"
        locks.mkdir(exist_ok=True)
        owner = json.dumps({"job": self.id, "pid": self.rec["pid"], "pid_start": self.rec["pid_start"]}).encode()
        try:
            for lesson in lessons:
                path = locks / f"{_lesson_key(lesson)}.lock"
                for _ in range(5):
                    try:
                        fd = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                    except FileExistsError:
                        held = _read_json(path)
                        if held is None:  # being written by another job right now
                            time.sleep(0.05)
                            held = _read_json(path)
                        if held is not None and is_alive(int(held.get("pid") or 0), held.get("pid_start")):
                            raise LessonBusy(lesson.slug, held.get("job", "?"))
                        path.unlink(missing_ok=True)  # stale lock of a dead job
                        continue
                    os.write(fd, owner)
                    os.close(fd)
                    self._locks.append(path)
                    break
                else:
                    raise LessonBusy(lesson.slug, "?")
        except BaseException:
            self._release()
            raise

    def _release(self) -> None:
        for path in self._locks:
            path.unlink(missing_ok=True)
        self._locks = []

    def _save(self) -> None:
        self.rec["updated"] = _now()
        _write_json(self.dir / f"{self.id}.json", self.rec)

    def log(self, message: str) -> None:
        if not self._log.closed:
            self._log.write(message + "\n")

    def event(self, event: str, **f) -> None:
        """Update the record from a render event (lesson_start, chunk, retry, encoding, lesson_done, error)."""
        r, now = self.rec, time.time()
        if event == "lesson_start":
            r.update(lesson=f["lesson"], total=f["total_chunks"], done=0, section=None)
        elif event == "chunk":
            r.update(lesson=f["lesson"], done=f["index"], total=f["total"], section=f.get("section", r["section"]))
            if not f.get("cached"):
                r["live_chunks"] += 1
                r["live_seconds"] += now - self._last
        elif event == "encoding":
            r["section"] = "encoding"
        elif event == "lesson_done":
            r["lessons_done"] += 1
        elif event == "error":
            r["error"] = f"{f.get('lesson')}: {f.get('message')}"
        self._last = now
        self._save()

    def finish(self, state: str) -> None:
        if self.rec["state"] != "running":
            return
        self.rec["state"] = state
        self._save()
        self._release()
        self._log.close()


def _tail(path: Path, n: int = LOG_TAIL) -> list[str]:
    try:
        return path.read_text(errors="replace").splitlines()[-n:]
    except OSError:
        return []


def _view(rec: dict, log_path: Path) -> dict:
    """The record as readers see it: a running job whose process is gone is failed; adds ETA and log tail."""
    out = {k: v for k, v in rec.items() if k not in ("live_chunks", "live_seconds", "pid_start")}
    if rec.get("state") == "running" and not is_alive(int(rec.get("pid") or 0), rec.get("pid_start")):
        out["state"] = "failed"
        out["error"] = rec.get("error") or "process died without finishing"
    eta = None
    if out["state"] == "running" and rec.get("live_chunks"):
        eta = round((rec["total"] - rec["done"]) * rec["live_seconds"] / rec["live_chunks"])
    out["eta_seconds"] = eta
    out["log"] = str(log_path)
    out["log_tail"] = _tail(log_path)
    return out


def get_job(root: Path, job_id: str) -> dict | None:
    d = jobs_dir(root)
    rec = _read_json(d / f"{job_id}.json")
    return _view(rec, d / f"{job_id}.log") if rec else None


def list_jobs(root: Path) -> list[dict]:
    """Running and recent jobs, newest first (ids sort by start time)."""
    prune(root)
    d = jobs_dir(root)
    out = []
    for p in sorted(d.glob("*.json"), reverse=True):
        rec = _read_json(p)
        if rec and rec.get("id"):
            out.append(_view(rec, d / f"{rec['id']}.log"))
    return out


def prune(root: Path, max_age: float = PRUNE_AFTER) -> None:
    """Delete finished job records (and logs) not updated for a few days."""
    d = jobs_dir(root)
    for p in d.glob("*.json"):
        rec = _read_json(p)
        if rec and _view(rec, d / f"{p.stem}.log")["state"] in FINISHED \
                and time.time() - _ts(rec.get("updated")) > max_age:
            p.unlink(missing_ok=True)
            (d / f"{p.stem}.log").unlink(missing_ok=True)


def cancel_job(root: Path, job_id: str, wait: float = 10.0) -> str:
    """SIGTERM a running render and wait for it to mark itself cancelled. Returns the final state."""
    d = jobs_dir(root)
    rec = _read_json(d / f"{job_id}.json")
    if rec is None:
        raise KeyError(job_id)
    if rec["state"] != "running":
        return rec["state"]
    pid, start = int(rec["pid"]), rec.get("pid_start")
    if is_alive(pid, start):
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            pass
        deadline = time.time() + wait
        while time.time() < deadline and is_alive(pid, start):
            time.sleep(0.05)
        if is_alive(pid, start):
            os.kill(pid, signal.SIGKILL)
            time.sleep(0.1)
    # The render marks itself cancelled; if it died first (or had to be killed), do it here.
    rec = _read_json(d / f"{job_id}.json") or rec
    if rec["state"] == "running":
        rec["state"] = "cancelled"
        rec["updated"] = _now()
        _write_json(d / f"{job_id}.json", rec)
        for lock in (d / "locks").glob("*.lock"):
            if (_read_json(lock) or {}).get("job") == job_id:
                lock.unlink(missing_ok=True)
    return rec["state"]
