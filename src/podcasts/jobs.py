"""The one render of this machine: a flock holding its pid and lessons, and a JSONL progress log.

`render.lock` (machine-wide) is held, via flock, by the process that renders; the kernel releases it when
that process dies, however it dies. `cache/render.log` gets one JSON object per line while it renders.
"""

from __future__ import annotations

import fcntl
import json
import os
import shutil
import signal
import time
from pathlib import Path

from .project import load_config

LOG_TAIL = 5
_held = None  # the open lock file of this process; closing it releases the lock


def lock_path() -> Path:
    env = os.environ.get("PODCAST_RENDER_LOCK")
    return Path(env) if env else Path.home() / ".cache" / "podcast" / "render.lock"


def log_path(root: Path) -> Path:
    return root / "cache" / "render.log"


class RenderBusy(RuntimeError):
    def __init__(self, lessons: list[str]):
        super().__init__(f"render running: {', '.join(lessons) or '?'}")
        self.lessons = lessons


def _read_holder(f) -> dict:
    """Pid and lessons the lock holder wrote; it may not have written them yet, so retry briefly."""
    for _ in range(20):
        f.seek(0)
        try:
            data = json.loads(f.read() or "null")
        except ValueError:
            data = None
        if isinstance(data, dict):
            return data
        time.sleep(0.025)
    return {}


def holder() -> dict | None:
    """The render holding the lock ({"pid", "lessons"}), or None: a try-lock shows whether it is held."""
    try:
        f = open(lock_path(), "r+")
    except OSError:
        return None
    with f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return _read_holder(f)
        return None  # got it, so nobody held it (released again when f closes)


def acquire(lessons: list[str]) -> None:
    """Take the machine-wide render lock for this process or raise RenderBusy naming the running lessons."""
    global _held
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+")  # no truncation: a refused render must not wipe the holder's record
    for attempt in range(3):  # a status probe holds the lock for an instant; a real render keeps it
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
            break
        except BlockingIOError:
            if attempt == 2:
                busy = RenderBusy(_read_holder(f).get("lessons") or [])
                f.close()
                raise busy
            time.sleep(0.1)
    f.seek(0)
    f.truncate()
    f.write(json.dumps({"pid": os.getpid(), "lessons": lessons}))
    f.flush()
    _held = f


def release() -> None:
    global _held
    if _held is not None:
        _held.close()
        _held = None


class RenderLog:
    """Append-only JSON lines of one render; every line carries a timestamp `t`."""

    def __init__(self, root: Path, lessons: list[str]):
        path = log_path(root)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(path, "w", buffering=1)  # a new render replaces the previous one's log
        self.event("render_start", pid=os.getpid(), lessons=lessons)

    def event(self, event: str, **fields) -> None:
        if not self._f.closed:
            self._f.write(json.dumps({"event": event, "t": round(time.time(), 3), **fields}) + "\n")

    def log(self, message: str) -> None:
        self.event("log", message=message)

    def finish(self, state: str) -> None:
        self.event("render_end", state=state)
        self._f.close()


def _iso(t: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(t))


def _read_log(root: Path) -> list[dict]:
    try:
        text = log_path(root).read_text(errors="replace")
    except OSError:
        return []
    out = []
    for line in text.splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue  # a partly written last line
        if isinstance(rec, dict) and rec.get("event"):
            out.append(rec)
    return out


def current_job(root: Path) -> dict | None:
    """The running render (lock held), else the last one in the log, as one record; None if there is none.

    Numbers come from the render's own log, so edits made while it runs do not change them.
    """
    load_config(root)  # a broken project is an error here as everywhere
    held = holder()  # the lock before the log: a render ends by writing render_end, then releasing the lock
    events = _read_log(root)
    if not events and held is None:
        return None
    start = next((e for e in events if e["event"] == "render_start"), {})
    r = {"id": time.strftime("%Y%m%d-%H%M%S", time.localtime(start["t"])) if start else "running",
         "pid": (held or start).get("pid"), "state": "running", "lessons": (held or start).get("lessons") or [],
         "lesson": None, "done": 0, "total": 0, "section": None, "started": _iso(start["t"]) if start else None,
         "updated": _iso(events[-1]["t"]) if events else None, "lessons_done": 0, "error": None}
    live = 0  # committed non-cached chunks of the active lesson
    mark = work_start = last_work = 0.0  # time of the last lesson_start/chunk; start of work; last computed chunk
    end = None
    for e in events:
        ev, t = e["event"], e["t"]
        if ev == "lesson_start":
            r.update(lesson=e["lesson"], total=e["total_chunks"], done=0, section=None)
            live, mark = 0, t
        elif ev == "chunk":
            # done counts committed chunks; the position `index` is not progress when chunks finish out of order
            committed = e["committed"] if "committed" in e else r["done"] + 1
            r.update(lesson=e["lesson"], done=max(r["done"], committed), total=e["total"],
                     section=e.get("section", r["section"]))
            if not e.get("cached"):
                if live == 0:
                    work_start = mark
                live, last_work = live + 1, t
            mark = t
        elif ev == "encoding":
            r["section"] = "encoding"
        elif ev == "lesson_done":
            r["lessons_done"] += 1
        elif ev == "error":
            r["error"] = f"{e.get('lesson')}: {e.get('message')}"
        elif ev == "render_end":
            end = e["state"]
    if held is None:  # not running: how it ended, or that it died without saying
        r["state"] = end or "failed"
        if end is None:
            r["error"] = r["error"] or "process died without finishing"
    # ETA: wall-clock seconds per committed non-cached chunk (checks and retries included) times chunks left
    rate = (last_work - work_start) / live if live else None
    r["eta_seconds"] = round((r["total"] - r["done"]) * rate) if r["state"] == "running" and live else None
    r["log"] = str(log_path(root))
    r["log_tail"] = [e["message"] for e in events if e["event"] == "log"][-LOG_TAIL:]
    return r


def empty_tmp(root: Path) -> None:
    """Remove everything in cache/tmp: only the lock holder writes there, so what is left is from a dead render."""
    tmp = root / "cache" / "tmp"
    if not tmp.is_dir():
        return
    for f in tmp.iterdir():
        if f.is_dir() and not f.is_symlink():
            shutil.rmtree(f, ignore_errors=True)
        else:
            f.unlink(missing_ok=True)


def cancel_render(wait: float = 10.0) -> bool:
    """Signal the render's process group if (and only if) a try-lock shows the lock held. False: none running."""
    held = holder()
    if held is None:
        return False
    pid = int(held.get("pid") or 0)
    if pid <= 0:
        raise RuntimeError("the running render did not record its pid")
    try:
        os.killpg(pid, signal.SIGTERM)  # the render leads its own session, so pid is its group id
    except ProcessLookupError:
        return True
    deadline = time.time() + wait
    while time.time() < deadline and holder() is not None:
        time.sleep(0.05)
    if holder() is not None:
        try:
            os.killpg(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        time.sleep(0.1)
    return True
