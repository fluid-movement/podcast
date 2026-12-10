"""`podcast` command line."""

from __future__ import annotations

import contextlib
import functools
import json
import os
import shutil
import signal
import sys
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated, Optional

import typer

# hf-xet downloads stall silently on this connection; plain HTTP times out and retries instead.
os.environ.setdefault("HF_HUB_DISABLE_XET", "1")

from .project import (
    FormatError, Lesson, check_lesson, config_report, duplicate_ids, episode_warnings, find_lessons,
    find_root, id_error, lesson_status, load_config, model_warning, set_values, writer_notice,
)

app = typer.Typer(no_args_is_help=True, add_completion=False,
                  help="Turn markdown lesson notes into audio lessons with local TTS.")
voice_app = typer.Typer(no_args_is_help=True, help="Manage reference voices in voices/.")
app.add_typer(voice_app, name="voice")

Paths = Annotated[list[Path], typer.Argument(help="Lesson .md files or folders (default: lessons/)")]


def _paths(paths: list[Path] | None) -> list[Path]:
    if paths:
        return paths
    root = find_root(Path.cwd())
    return [root / "lessons"]


def _load(paths: list[Path] | None) -> list[Lesson]:
    return [Lesson.load(p) for p in find_lessons(_paths(paths))]


def _project_lessons(lessons: list[Lesson]) -> list[Lesson]:
    """Every lesson of the project (duplicate ids can involve lessons outside the paths asked for)."""
    if not lessons:
        return lessons
    root = lessons[0].root
    try:
        everyone = [Lesson.load(p) for p in find_lessons([root / "lessons"])] if (root / "lessons").is_dir() else []
    except FormatError:
        return lessons
    mine = {les.notes for les in lessons}
    return lessons + [les for les in everyone if les.notes not in mine]


def _fail(message: str, as_json: bool, code: int = 1):
    """One clean error: a line on stderr, or {"error": ...} on stdout with --json. Never a traceback."""
    if as_json:
        print(json.dumps({"error": message}, indent=2))
    else:
        typer.secho(f"error: {message}", fg="red", err=True)
    raise typer.Exit(code)


def _clean_errors(fn):
    """Every command fails cleanly: {"error": ...} on stdout with --json, else one line on stderr; exit 1."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (typer.Exit, typer.Abort, KeyboardInterrupt, SystemExit):
            raise
        except Exception as e:
            known = isinstance(e, (FormatError, OSError)) or any(c.__name__ == "FeedError" for c in type(e).__mro__)
            msg = str(e) if known and str(e) else f"{type(e).__name__}: {e}"
            _fail(msg, bool(kwargs.get("as_json")))
    return wrapper


def _render_in_own_session() -> int:
    """Run this same command as a child that leads its own session; wait for it and return its exit code.

    `podcast cancel` signals that session's process group, so the render and its children (ffmpeg) end together,
    and a terminal closing does not reach it. The child takes the render lock, never this process.
    """
    import subprocess

    child = subprocess.Popen([sys.executable, *sys.orig_argv[1:]], start_new_session=True)

    def forward(signum, frame):
        try:
            os.killpg(child.pid, signum)
        except ProcessLookupError:
            pass

    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, forward)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    while True:
        try:
            return child.wait()
        except KeyboardInterrupt:
            pass


def _stay_awake(name: str) -> None:
    """Re-exec under `awake run` so the Mac stays awake exactly as long as this command runs."""
    if os.environ.get("AWAKE_ID") or os.environ.get("PODCAST_NO_AWAKE") or not shutil.which("awake"):
        return
    os.execvp("awake", ["awake", "run", name, "--", sys.argv[0], *sys.argv[1:]])


@app.command()
@_clean_errors
def status(paths: Paths = None, as_json: Annotated[bool, typer.Option("--json")] = False):
    """Show each lesson's state: needs-script, script-outdated, needs-audio, audio-outdated or done."""
    lessons = _load(paths)
    rows = [lesson_status(lesson) for lesson in lessons]
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print("no lessons found")
    colors = {"done": "green", "needs-audio": "yellow", "needs-script": "yellow"}
    for r in rows:
        typer.secho(f"{r['state']:<16}", fg=colors.get(r["state"], "red"), nl=False)
        print(f" {r['notes']}  — {r['title']}{'  (hand-edited script)' if r['hand_edited'] else ''}", end="")
        if r["state"] != "done" and r["chunks_to_synthesize"] is not None:
            todo = r["chunks_to_synthesize"]
            print(f"  [{'re-encode only' if todo == 0 else f'{todo} chunks to synthesize'}]")
        else:
            print()
        for p in r["problems"]:
            typer.secho(f"{'':17}! {p}", fg="red")
    notice = writer_notice(lessons)
    if notice and not as_json:
        typer.secho(f"note: {notice} (podcast script --force rewrites)", fg="yellow")


@app.command()
@_clean_errors
def check(paths: Paths = None, as_json: Annotated[bool, typer.Option("--json")] = False):
    """Validate lesson frontmatter, scripts and voices. Exits 1 if anything is wrong."""
    lessons = _load(paths)
    duplicates = duplicate_ids(_project_lessons(lessons))
    results = {str(lesson.notes.relative_to(lesson.root)): check_lesson(lesson) + duplicates.get(lesson.notes, [])
               for lesson in lessons}
    warnings = episode_warnings(_project_lessons(lessons))
    if lessons:
        warnings += [w for w in (model_warning(lessons[0].config), writer_notice(lessons)) if w]
    if as_json:
        print(json.dumps(results | ({"_warnings": warnings} if warnings else {}), indent=2))
    else:
        for name, problems in results.items():
            if problems:
                typer.secho(f"✗ {name}", fg="red")
                for p in problems:
                    print(f"    {p}")
            else:
                typer.secho(f"✓ {name}", fg="green")
        for w in warnings:
            typer.secho(f"warning: {w}", fg="yellow")
    if any(results.values()):
        raise typer.Exit(1)


@app.command()
@_clean_errors
def script(paths: Paths = None,
           force: Annotated[bool, typer.Option(
               help="Rewrite even if up to date or edited by hand (the old file is kept as .script.md.prev)")] = False):
    """Write the spoken script (<name>.script.md) for each lesson that has none or whose inputs changed."""
    from .project import script_state
    from .scriptgen import HandEdited, generate_script

    lessons = _load(paths)
    clash = id_error(lessons, _project_lessons(lessons))
    if clash:
        _fail(clash, False)
    for lesson in lessons:
        if lesson.script_path.exists() and not force and not script_state(lesson)[0]:
            print(f"skip {lesson.script_path.name} (up to date; --force to rewrite)")
            continue
        try:
            generate_script(lesson, log=lambda m: print(f"[{lesson.slug}] {m}"), force=force)
            print(f"wrote {lesson.script_path.relative_to(lesson.root)}")
        except (RuntimeError, HandEdited) as e:
            typer.secho(f"[{lesson.slug}] {e}", fg="red", err=True)
            raise typer.Exit(1)


@contextmanager
def _stdout_to_stderr():
    """Send everything written to stdout, by Python or native code, to stderr.

    Yields a writer for the real stdout, for output that must stay machine-readable.
    """
    sys.stdout.flush()
    try:
        on_fd1 = sys.stdout.fileno() == 1
    except (AttributeError, OSError, ValueError):  # captured stdout, e.g. in tests
        on_fd1 = False
    old, sys.stdout = sys.stdout, sys.stderr
    if not on_fd1:
        try:
            yield old
        finally:
            sys.stdout = old
        return
    saved = os.dup(1)
    real = os.fdopen(os.dup(saved), "w", buffering=1)
    os.dup2(2, 1)
    try:
        yield real
    finally:
        sys.stdout = old
        real.flush()
        real.close()
        os.dup2(saved, 1)
        os.close(saved)


class _Tolerant:
    """A stream that survives its reader going away.

    A render outlives whoever started it (the TUI quits, a terminal or an agent's shell closes):
    on a broken pipe the underlying file descriptor is pointed at /dev/null, so later writes,
    including native ones and the final flush at exit, go nowhere instead of killing the job.
    """

    def __init__(self, stream):
        self._s = stream

    def _drop(self) -> None:
        try:
            fd = self._s.fileno()
        except (AttributeError, OSError, ValueError):
            fd = None
        null = open(os.devnull, "w")
        if fd is not None:
            os.dup2(null.fileno(), fd)
        else:
            self._s = null

    def write(self, data):
        try:
            return self._s.write(data)
        except (BrokenPipeError, OSError, ValueError):
            self._drop()
            return len(data)

    def flush(self):
        try:
            self._s.flush()
        except (BrokenPipeError, OSError, ValueError):
            self._drop()

    def __getattr__(self, name):
        return getattr(self._s, name)


@app.command()
@_clean_errors
def render(paths: Paths = None,
           force: Annotated[bool, typer.Option(help="Re-assemble even if up to date")] = False,
           progress_json: Annotated[bool, typer.Option(
               "--progress-json", help="Print progress as JSON lines on stdout (logs go to stderr)")] = False):
    """Write missing scripts, render audio and assemble the MP3 for each lesson that isn't done."""
    lessons = _load(paths)
    clash = id_error(lessons, _project_lessons(lessons))
    if clash:
        typer.secho(f"error: {clash}", fg="red", err=True)
        raise typer.Exit(1)
    todo = [lesson for lesson in lessons if force or lesson_status(lesson)["state"] != "done"]
    if not todo:
        print("everything is up to date", file=sys.stderr if progress_json else sys.stdout)
        return
    # Re-exec under `awake run` before touching file descriptors: an exec inherits them.
    _stay_awake("podcast-render")
    if not os.environ.get("PODCAST_RENDER_INLINE") and os.getsid(0) != os.getpid():
        raise typer.Exit(_render_in_own_session())

    from .jobs import RenderLog, acquire, empty_tmp, leave_queue, release

    keys = [lesson.key for lesson in todo]

    def queued(running: list[str]) -> None:
        print(f"waiting for the running render ({', '.join(running) or '?'}); queued: {', '.join(keys)}",
              file=sys.stderr, flush=True)
        if progress_json:
            print(json.dumps({"event": "queued", "lessons": keys, "running": running}), flush=True)

    def leave(signum, frame):  # cancelled while waiting: leave the queue
        leave_queue()
        os._exit(128 + signum)

    try:
        signal.signal(signal.SIGTERM, leave)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)
    except ValueError:  # not the main thread
        pass
    acquire(keys, on_queued=queued)
    # a render that held the lock while this one waited may have finished some of these
    todo = [lesson for lesson in todo if force or lesson_status(lesson)["state"] != "done"]
    if not todo:
        release()
        print("everything is up to date", file=sys.stderr if progress_json else sys.stdout)
        return
    empty_tmp(todo[0].root)  # holding the lock: nothing else writes there, leftovers are from a dead render
    job = RenderLog(todo[0].root, [lesson.key for lesson in todo])

    def on_term(signum, frame):  # `podcast cancel` sends SIGTERM
        job.log("cancelled")
        job.finish("cancelled")
        release()
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(128 + signum)

    try:
        signal.signal(signal.SIGTERM, on_term)
        signal.signal(signal.SIGHUP, signal.SIG_IGN)  # keep rendering when the terminal closes
    except ValueError:  # not the main thread
        pass
    sys.stdout, sys.stderr = _Tolerant(sys.stdout), _Tolerant(sys.stderr)

    state = "failed"
    try:
        with contextlib.ExitStack() as stack:
            events_out = _Tolerant(stack.enter_context(_stdout_to_stderr())) if progress_json else sys.stdout

            def emit(event: str, **fields) -> None:
                job.event(event, **fields)
                if progress_json:
                    events_out.write(json.dumps({"event": event, **fields}) + "\n")
                    events_out.flush()

            from .render import render_lesson
            from .scriptgen import generate_script

            failed = 0
            for lesson in todo:
                def log(m, s=lesson.slug):  # stderr in JSON mode
                    print(f"[{s}] {m}", flush=True)
                    job.log(f"[{s}] {m}")

                try:
                    if not lesson.script_path.exists():
                        generate_script(lesson, log=log)
                        emit("script_written", lesson=lesson.key)
                    elif lesson_status(lesson)["state"] == "script-outdated":
                        log("note: notes changed since the script was written (podcast script --force to rewrite)")
                    problems = check_lesson(lesson)
                    if problems:
                        raise RuntimeError("fix these first:\n  " + "\n  ".join(problems))
                    out = render_lesson(lesson, log=log, emit=emit)
                    log(f"done → {out.relative_to(lesson.root)}")
                except Exception as e:  # keep going with the other lessons
                    failed += 1
                    job.log(f"[{lesson.slug}] failed: {e}")
                    emit("error", lesson=lesson.key, message=str(e))
                    print(f"[{lesson.slug}] failed: {e}", file=sys.stderr, flush=True)
        state = "failed" if failed else "done"
    finally:
        job.finish(state)
        release()
    if failed:
        raise typer.Exit(1)


def _feed_config() -> tuple[Path, dict]:
    root = find_root(Path.cwd())
    return root, load_config(root).data


def _report(summary: dict, as_json: bool, lines: list[str]) -> None:
    if as_json:
        print(json.dumps(summary, indent=2))
    else:
        print("\n".join(lines))


@app.command()
@_clean_errors
def publish(as_json: Annotated[bool, typer.Option("--json")] = False,
            dry_run: Annotated[bool, typer.Option("--dry-run", help="Upload nothing; list changes against the live feed.")] = False,
            remove: Annotated[bool, typer.Option(
                "--remove", help="Also remove live episodes whose lesson is gone (otherwise publish refuses).")] = False):
    """Publish the feed to the S3 bucket in .env (S3_URL), below publish.prefix; safe to repeat.

    The live feed.xml is the only published state. Order: upload missing audio and cover, replace feed.xml,
    then delete bucket objects neither the feed nor a retired entry younger than 7 days references.
    Episodes whose lesson is gone are removed only with --remove.

    --json prints episodes, new_episodes, updated_episodes, removed_episodes, pruned (object list), feed_url and
    hub ("notified", "skipped" for a local folder, or "failed: <reason>"; a failure does not fail the publish).

    --dry-run (needs the bucket; offline is an error starting with "offline") compares the lessons with the live
    feed and prints {"published": bool, "new": [{"guid", "title"}], "changed": [{"guid", "title", "fields"}],
    "removed": [{"guid", "title"}], "feed": [changed channel fields, e.g. "cover"]}. With --json an error is
    {"error": "..."}.
    """
    from . import publish as publisher

    root, cfg = _feed_config()
    if dry_run:
        changes = publisher.dry_run(root, cfg)
        _report(changes, as_json, [f"{len(changes[k])} {k}" for k in ("new", "changed", "removed", "feed")])
        return
    summary = publisher.publish(root, cfg, remove=remove)
    _report(summary, as_json, [f"published {summary['episodes']} episodes to {summary['remote']}"
                               f" ({summary['new_episodes']} new, {summary['updated_episodes']} updated, "
                               f"{summary['removed_episodes']} removed, {len(summary['pruned'])} pruned)",
                               f"subscribe to: {summary['feed_url']}"]
            + ([f"warning: podcast apps were not notified ({summary['hub']}); they find the change at their "
                "next regular check"] if summary["hub"].startswith("failed") else []))


@app.command()
@_clean_errors
def jobs(as_json: Annotated[bool, typer.Option("--json")] = False):
    """Show the running render (from the render lock and its log), or the last one, with progress, ETA and log tail."""
    from .jobs import current_job, waiting_jobs

    job = current_job(find_root(Path.cwd()))
    rows = waiting_jobs()
    if job:
        rows = [job, *rows] if job["state"] == "running" else [*rows, job]
    if as_json:
        print(json.dumps(rows, indent=2))
        return
    if not rows:
        print("no render")
    for r in rows:
        colors = {"running": "yellow", "waiting": "cyan", "done": "green"}
        eta = f"  eta {r['eta_seconds'] // 60}m{r['eta_seconds'] % 60:02d}s" if r["eta_seconds"] is not None else ""
        typer.secho(f"{r['state']:<9}", fg=colors.get(r["state"], "red"), nl=False)
        print(f" pid {r['pid']}  {r['lesson'] or ','.join(r['lessons'])}  {r['done']}/{r['total']}"
              f"{'  [' + r['section'] + ']' if r['section'] else ''}{eta}")
        for line in r["log_tail"]:
            print(f"    {line}")


@app.command()
@_clean_errors
def cancel():
    """Stop every waiting render, then the running one (however started), with child processes. Does nothing if none."""
    from .jobs import cancel_render

    if not cancel_render():
        typer.secho("error: no render running", fg="red", err=True)
        raise typer.Exit(1)
    print("cancelled")


@app.command()
@_clean_errors
def config(file: Annotated[Path, typer.Argument(help="Lesson .md file")],
           as_json: Annotated[bool, typer.Option("--json")] = False):
    """Show a lesson's effective settings and where each value comes from (default or lesson)."""
    report = config_report(Lesson.load(file))
    if as_json:
        print(json.dumps(report, indent=2))
        return
    print(f"{report['lesson']}  — {report['title']}  [{report['state']}]")
    for k, v in report["settings"].items():
        print(f"  {k:<28} {v['value']!r:<40} ({v['source']})")


@app.command("set")
@_clean_errors
def set_(file: Annotated[Path, typer.Argument(help="Lesson .md file (any lesson with --project)")],
         assignments: Annotated[list[str], typer.Argument(help="key=value; dotted keys, YAML values")],
         project: Annotated[bool, typer.Option("--project", help="Edit podcast.yaml instead")] = False):
    """Edit lesson frontmatter (or podcast.yaml with --project); exits 1 if the result fails `check`."""
    try:
        problems = set_values(file, assignments, project)
    except (FormatError, OSError) as e:
        typer.secho(f"error: {e}", fg="red", err=True)
        raise typer.Exit(1)
    if problems:
        for p in problems:
            typer.secho(f"✗ {p}", fg="red", err=True)
        typer.secho("not changed", fg="red", err=True)
        raise typer.Exit(1)
    print("updated " + ("podcast.yaml" if project else str(file)))


@voice_app.command("add")
@_clean_errors
def voice_add(name: str, clip: Path,
              seconds: Annotated[float, typer.Option(help="Target reference length")] = 15.0):
    """Save a reference voice: trim the clip at a pause near --seconds and transcribe it."""
    from .voices import add_voice

    root = find_root(Path.cwd())
    wav, txt = add_voice(root, name, clip, seconds)
    print(f"saved {wav.relative_to(root)} and {txt.relative_to(root)}")
    print(f"transcript: {txt.read_text().strip()}")


@voice_app.command("list")
@_clean_errors
def voice_list(as_json: Annotated[bool, typer.Option("--json")] = False):
    """List saved voices."""
    from .voices import list_voices

    root = find_root(Path.cwd())
    if as_json:
        rows = []
        for name, secs, ok in list_voices(root):
            txt = root / "voices" / f"{name}.txt"
            rows.append({"name": name, "seconds": round(secs, 2),
                         "transcript": txt.read_text().strip() if ok else None})
        print(json.dumps(rows, indent=2))
        return
    for name, secs, ok in list_voices(root):
        print(f"{name:<24} {secs:5.1f}s" + ("" if ok else "   (missing transcript .txt)"))


@app.command("download-model")
@_clean_errors
def download_model():
    """Download the TTS model once; after that the model loads offline and `check` and `status` can key chunks."""
    from .engines import engine_for

    root = find_root(Path.cwd())
    try:
        engine = engine_for(load_config(root).tts)
        with _stdout_to_stderr():
            engine.download()
        print(engine.identity().splitlines()[0] + ": ready")
    except (RuntimeError, FormatError) as e:
        typer.secho(f"error: {e}", fg="red", err=True)
        raise typer.Exit(1)


@app.command()
@_clean_errors
def preview(voice: str,
            text: Annotated[Optional[str], typer.Option("--text", help="Sample text")] = None,
            out: Annotated[Optional[Path], typer.Option("--out", help="Also copy the WAV here")] = None):
    """Render a short sample of a voice with the current TTS settings and print the WAV path."""
    from .render import preview_voice

    root = find_root(Path.cwd())
    try:
        with _stdout_to_stderr():  # model loading prints to stdout; keep it for the path only
            wav = preview_voice(root, voice, text)
    except (RuntimeError, FormatError) as e:
        typer.secho(f"error: {e}", fg="red", err=True)
        raise typer.Exit(1)
    if out:
        out.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(wav, out)
        wav = out
    print(wav.resolve())


@app.command()
@_clean_errors
def bench(lesson: Annotated[Path, typer.Argument(help="Lesson .md file whose first chunks are synthesized")]):
    """Measure tts.max_batch on this machine: the lesson's first 24 chunks at batch sizes 1, 2, 4 and 8.

    Runs real TTS and Whisper, writes only to cache/tmp, and refuses while a render runs.
    """
    from .render import bench_lesson

    try:
        les = Lesson.load(lesson)
        with _stdout_to_stderr() as out:  # model loading prints to stdout; the table goes to the real stdout
            print(f"{'batch':>5} {'chunks':>6} {'audio/s':>8} {'synth s':>8} {'check s':>8} {'peak MB':>8} "
                  f"{'cap hits':>8} {'mean WER':>8}", file=out, flush=True)
            bench_lesson(les, on_row=lambda r: print(
                f"{r['max_batch']:>5} {r['chunks']:>6} {r['audio_per_s']:>8.2f} {r['synth_s']:>8.1f} "
                f"{r['check_s']:>8.1f} {r['peak_mb']:>8.0f} {r['cap_hits']:>8} {r['mean_wer']:>8.3f}",
                file=out, flush=True))
    except (RuntimeError, FormatError) as e:
        typer.secho(f"error: {e}", fg="red", err=True)
        raise typer.Exit(1)


if __name__ == "__main__":
    app()
