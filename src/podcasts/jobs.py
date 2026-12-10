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


class RenderBusy(RuntimeError):
    """try_acquire found the lock held or renders waiting; `lessons` names them."""

    def __init__(self, lessons: list[str]):
        super().__init__(f"render running: {', '.join(lessons) or '?'}")
        self.lessons = lessons


def queue_dir() -> Path:
    return lock_path().parent / "queue"  # beside the lock: ~/.cache/podcast/queue, or next to PODCAST_RENDER_LOCK


def _queue_live(path: Path) -> bool:
    """A registration is live while its waiter holds its flock; a free one is stale and is removed."""
    try:
        f = open(path)
    except OSError:
        return False
    with f:
        try:
            fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
    path.unlink(missing_ok=True)
    return False


def waiters() -> list[dict]:
    """The live waiting renders, oldest first: {"pid", "lessons", "path", "t"}."""
    out = []
    for path in sorted(queue_dir().glob("*.json")):
        if not _queue_live(path):
            continue
        try:
            rec = json.loads(path.read_text())
        except (OSError, ValueError):
            continue
        if isinstance(rec, dict) and rec.get("pid"):
            out.append({**rec, "path": path, "t": int(path.name.split("-")[0]) / 1e9})
    return out


def _try_lock(f) -> bool:
    try:
        fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except BlockingIOError:
        return False


def _take(f, lessons: list[str]) -> None:
    global _held
    f.seek(0)
    f.truncate()
    f.write(json.dumps({"pid": os.getpid(), "lessons": lessons}))
    f.flush()
    _held = f


def try_acquire(lessons: list[str]) -> None:
    """Take the render lock without waiting or queueing, or raise RenderBusy naming the running (else waiting) lessons.

    Waiters count as busy: a caller that must not wait (a voice preview) must not jump the queue either.
    """
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+")
    for attempt in range(3):  # a status probe holds the lock for an instant
        ws = waiters()
        if not ws and _try_lock(f):
            return _take(f, lessons)
        if attempt == 2:
            names = (_read_holder(f).get("lessons") if holder() is not None else None) or \
                [x for w in ws for x in w.get("lessons") or []]
            f.close()
            raise RenderBusy(names)
        time.sleep(0.1)


def acquire(lessons: list[str], on_queued=None) -> None:
    """Take the machine-wide render lock for this process.

    If it is held (or older renders wait), register in the queue and wait; the oldest live waiter takes the lock
    next. `on_queued(running_lessons)` is called once when this render starts to wait.
    """
    path = lock_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    f = open(path, "a+")  # no truncation: a waiting render must not wipe the holder's record
    for attempt in range(3):  # a status probe holds the lock for an instant; a real render keeps it
        if not waiters() and _try_lock(f):
            return _take(f, lessons)
        if attempt < 2:
            time.sleep(0.1)
    qdir = queue_dir()
    qdir.mkdir(parents=True, exist_ok=True)
    reg = qdir / f"{time.time_ns()}-{os.getpid()}.json"
    tmp = reg.with_suffix(".tmp")
    rf = open(tmp, "w")
    fcntl.flock(rf, fcntl.LOCK_EX)
    rf.write(json.dumps({"pid": os.getpid(), "lessons": lessons}))
    rf.flush()
    os.rename(tmp, reg)  # visible only once complete; the flock stays with the open file
    global _waiting
    _waiting = reg
    try:
        if on_queued:
            on_queued(_read_holder(f).get("lessons") or [])
        while True:
            first = next(iter(waiters()), None)
            if first and first["path"] == reg and _try_lock(f):
                break
            time.sleep(0.05)
        _take(f, lessons)
    finally:
        leave_queue()
        rf.close()


_waiting = None  # this process's registration file while it waits


def leave_queue() -> None:
    global _waiting
    if _waiting is not None:
        _waiting.unlink(missing_ok=True)
        _waiting = None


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


def _signal(pid: int, sig: int) -> None:
    """Signal a render's process group (it leads its own session), else just the process."""
    try:
        if os.getpgid(pid) == pid:
            os.killpg(pid, sig)
        else:
            os.kill(pid, sig)
    except ProcessLookupError:
        pass


def _stop_waiters(deadline: float) -> bool:
    """SIGTERM every live waiter and wait until they are gone (SIGKILL after the deadline). True: any existed."""
    ws = waiters()
    for w in ws:
        _signal(int(w["pid"]), signal.SIGTERM)
    while ws and time.time() < deadline and waiters():
        time.sleep(0.05)
    for w in waiters():
        _signal(int(w["pid"]), signal.SIGKILL)
        time.sleep(0.1)
    for w in ws:
        Path(w["path"]).unlink(missing_ok=True)
    return bool(ws)


def cancel_render(wait: float = 10.0) -> bool:
    """Stop every waiting render, then the running one (a try-lock shows it held). False: nothing was running."""
    deadline = time.time() + wait
    any_stopped = False
    for _ in range(5):  # a waiter may take the lock while the holder ends: repeat until nothing is left
        stopped = _stop_waiters(deadline)
        held = holder()
        if held is not None:
            _stop_holder(held, deadline)
        any_stopped = any_stopped or stopped or held is not None
        if not stopped and held is None:
            break
    return any_stopped


def _stop_holder(held: dict, deadline: float) -> None:
    pid = int(held.get("pid") or 0)
    if pid <= 0:
        raise RuntimeError("the running render did not record its pid")
    _signal(pid, signal.SIGTERM)
    while time.time() < deadline and holder() is not None:
        time.sleep(0.05)
    if holder() is not None:
        _signal(pid, signal.SIGKILL)
        time.sleep(0.1)


def waiting_jobs() -> list[dict]:
    """One `jobs` record per waiting render, oldest first, state "waiting"."""
    return [{"id": f"queued-{w['path'].stem}", "pid": w["pid"], "state": "waiting", "lessons": w.get("lessons") or [],
             "lesson": None, "done": 0, "total": 0, "section": None, "started": _iso(w["t"]), "updated": _iso(w["t"]),
             "lessons_done": 0, "error": None, "eta_seconds": None, "log": None, "log_tail": []}
            for w in waiters()]
