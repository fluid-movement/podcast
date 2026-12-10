"""Script -> chunk audio (cached, Whisper-checked) -> MP3 with chapters."""

from __future__ import annotations

import json
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .audio import ends_voiced, finish_chunk, read_wav, write_wav
from .engines import Settings, Voice, engine_for
from .plan import Plan, Step, audio_path, chunk_cache_dir, chunk_key, episode_files, plan
from .project import FormatError, Lesson
from .stt import DEFAULT_STT, transcribe, word_error_rate


CAP_RAISE = 2  # a try that hit the engine's token cap is retried with the cap this many times higher


def _write_atomic(path: Path, data: bytes | str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data if isinstance(data, bytes) else data.encode())
    tmp.replace(path)


def render_chunks(lesson: Lesson, p: Plan, steps: list[Step], ref_wav: Path, cache: Path, tmp_dir: Path, log,
                  on_retry=None, on_done=None, on_start=None, stats: dict | None = None,
                  max_batch: int | None = None, retries: int | None = None) -> dict[str, Path]:
    """Produce the planned chunks of one lesson (or reuse the cache) in rounds.

    The missing chunks are sorted by text length and synthesized in batches of up to `tts.max_batch`. Every try
    gets the Whisper and clean-ending check; chunks that fail (WER, cut-off end, token cap) form the next round,
    up to `check.retries` more rounds, then the best try per chunk is kept. A chunk is stored under `step.key`
    only, as soon as it is final; a stored chunk is never rewritten. `on_done(step, path, cached)` is called once
    per distinct chunk when it is final; `on_retry(step, attempt, wer)` each time a try misses and another follows;
    `on_start(step)` just before a chunk's first try. With `max_batch` 1 nothing is batched, so chunks go one after
    the other in plan order, each through all its tries, exactly as a single-chunk render always did.

    `max_batch` and `retries` override the configured values (bench). A `stats` dict, if given, accumulates
    `synth_s` and `check_s` (seconds), `audio_s` (seconds of audio made), `cap_hits` and `wers` (one per try).
    """
    chk = lesson.config.get("check", {})
    tts = lesson.config["tts"]
    stt_model = chk.get("stt_model", DEFAULT_STT)
    max_wer = float(chk.get("max_wer", 0.12))
    retries = int(chk.get("retries", 2)) if retries is None else retries
    max_batch = max(1, int(tts.get("max_batch", 1)) if max_batch is None else max_batch)
    out: dict[str, Path] = {}
    pending: list[Step] = []
    seen: set[str] = set()
    for step in steps:
        if step.key in seen:
            continue
        seen.add(step.key)
        wav = cache / f"{step.key}.wav"
        if wav.exists():
            out[step.key] = wav
            if on_done:
                on_done(step, wav, True)
        else:
            pending.append(step)
    if not pending:
        return out

    engine = engine_for(tts)
    voice = Voice(ref_wav, p.ref_text)
    best: dict[str, tuple[tuple, float, bool, Path]] = {}  # key -> (rank, wer, clean, wav)
    cap_factor = {s.key: 1 for s in pending}

    def commit(step: Step) -> None:
        out[step.key] = _commit(step, best[step.key], cache, tmp_dir)
        if on_done:
            on_done(step, out[step.key], False)

    def run_rounds(pending: list[Step]) -> None:
        for attempt in range(retries + 1):
            failed: list[Step] = []
            # a batch shares its settings, so chunks with a raised cap batch among themselves; within one, by length
            order = sorted(pending, key=lambda s: (cap_factor[s.key], len(s.text)))
            batches: list[list[Step]] = []
            for step in order:
                if batches and len(batches[-1]) < max_batch and cap_factor[batches[-1][0].key] == cap_factor[step.key]:
                    batches[-1].append(step)
                else:
                    batches.append([step])
            for batch in batches:
                if attempt == 0 and on_start:
                    for step in batch:
                        on_start(step)
                t0 = time.time()
                got = engine.synthesize([s.text for s in batch], voice,
                                        Settings(p.temperature, p.seed + attempt, p.language, cap_factor[batch[0].key]))
                if len(got) != len(batch):
                    raise RuntimeError(f"engine returned {len(got)} results for {len(batch)} texts")
                took = time.time() - t0
                if stats is not None:
                    stats["synth_s"] = stats.get("synth_s", 0.0) + took
                for step, res in zip(batch, got):
                    key, text = step.key, step.text
                    audio, sr, hit_cap = res.audio, res.sample_rate, res.hit_cap
                    if not len(audio):
                        raise RuntimeError("TTS returned no audio")
                    cand = tmp_dir / f"{key}.try{attempt}.wav"
                    clean = not ends_voiced(audio, sr)  # judged on the raw output: trimming would hide a cut-off
                    write_wav(cand, finish_chunk(audio, sr), sr)
                    t1 = time.time()
                    heard = transcribe(cand, stt_model) if max_wer < 1 else text
                    wer = word_error_rate(text, heard)
                    if stats is not None:
                        stats["check_s"] = stats.get("check_s", 0.0) + time.time() - t1
                        stats["audio_s"] = stats.get("audio_s", 0.0) + len(audio) / sr
                        stats["cap_hits"] = stats.get("cap_hits", 0) + bool(hit_cap)
                        stats.setdefault("wers", []).append(wer)
                    log(f"  chunk {key[:6]} try {attempt + 1}: {len(audio) / sr:4.1f}s audio in {took:4.1f}s"
                        + (f" (batch of {len(batch)})" if len(batch) > 1 else "") + f", WER {wer:.2f}"
                        + ("" if clean else ", ends cut off") + (", hit the token cap" if hit_cap else ""))
                    over = wer > max_wer
                    clean = clean and not hit_cap  # a take stopped at the token cap is cut off, whatever its last samples are
                    # no cap hit + meets WER + clean end, then meets WER, then lowest WER
                    rank = (hit_cap, over, False if over else not clean, wer)
                    if key not in best or rank < best[key][0]:
                        best[key] = (rank, wer, clean, cand)
                    if hit_cap:
                        cap_factor[key] *= CAP_RAISE  # the retry gets a higher cap
                    if not over and clean:
                        commit(step)
                        continue
                    if over:
                        log(f"    heard: {heard[:160]}")
                    if attempt < retries:
                        failed.append(step)
                        if on_retry:
                            on_retry(step, attempt + 1, wer)
                        continue
                    _, best_wer, best_clean, _ = best[key]
                    if best_wer > max_wer:
                        log(f"  ! chunk {key[:6]} still at WER {best_wer:.2f} after {retries + 1} tries; keeping the best")
                    elif not best_clean:
                        log(f"  ! chunk {key[:6]} still ends cut off after {retries + 1} tries; keeping the best")
                    commit(step)
            pending = failed
            if not pending:
                break

    # no batching at max_batch 1: one chunk after the other, plan order, all its tries
    for wave in ([[s] for s in pending] if max_batch == 1 else [pending]):
        run_rounds(wave)
    return out


def _commit(step: Step, best: tuple, cache: Path, tmp_dir: Path) -> Path:
    _, best_wer, best_clean, best_path = best
    key = step.key
    cache.mkdir(parents=True, exist_ok=True)
    _write_atomic(cache / f"{key}.json",
                  json.dumps({"text": step.text, "wer": round(best_wer, 3), "clean_end": best_clean}))
    out = cache / f"{key}.wav"
    best_path.replace(out)  # the wav appears last: a cached wav always has its json
    for leftover in tmp_dir.glob(f"{key}.try*.wav"):
        leftover.unlink()
    return out


def render_chunk(lesson: Lesson, p: Plan, step: Step, ref_wav: Path, cache: Path, tmp_dir: Path, log,
                 info: dict | None = None, on_retry=None) -> Path:
    """One planned chunk (or the cache) through `render_chunks`. `info["cached"]` tells whether the cache was used;
    `on_retry(attempt, wer)` is called each time a try misses the WER target and another one follows."""
    info = info if info is not None else {}

    def done(st, path, cached):
        info["cached"] = cached

    got = render_chunks(lesson, p, [step], ref_wav, cache, tmp_dir, log,
                        on_retry=(lambda st, attempt, wer: on_retry(attempt, wer)) if on_retry else None,
                        on_done=done)
    return got[step.key]


@dataclass
class Assembly:
    samples: np.ndarray
    sr: int
    chapters: list[tuple[str, float]]  # (title, start second), in script order
    total: float                       # seconds


def assemble(p: Plan, cache: Path) -> Assembly:
    """The episode from the plan and the chunk cache, purely: the same plan and chunks give the same samples
    and chapter starts, whatever order the chunks were produced in. Every speech chunk must be cached."""
    sr = None
    pieces: list[tuple[str, object]] = []
    for step in p.steps:
        if step.kind == "speech":
            samples, chunk_sr = read_wav(cache / f"{step.key}.wav")
            sr = sr or chunk_sr
            pieces.append(("speech", samples))
        elif step.kind == "pause":
            pieces.append(("pause", step.seconds))
        else:
            pieces.append(("chapter", step.title))
    sr = sr or 24000
    out: list[np.ndarray] = []
    chapters: list[tuple[str, float]] = []
    elapsed = 0.0
    for kind, v in pieces:
        if kind == "chapter":
            chapters.append((v, elapsed))
            continue
        arr = v if kind == "speech" else np.zeros(int(sr * v), dtype=np.float32)
        out.append(arr)
        elapsed += v if kind == "pause" else len(arr) / sr
    return Assembly(np.concatenate(out) if out else np.zeros(0, dtype=np.float32), sr, chapters, elapsed)


def render_lesson(lesson: Lesson, log=print, emit=None) -> Path:
    """Render a lesson by executing its plan. `emit(event, **fields)` receives progress events for front ends.

    Events name the lesson by its frontmatter id. A `chunk` event carries `index` (the chunk's position) and
    `committed` (how many chunks of this lesson are in the cache now): progress is the latter.
    """
    emit = emit or (lambda event, **fields: None)
    try:
        p = plan(lesson)  # computed once, here: an edit during the render leaves the lesson outdated
    except FormatError as e:
        raise RuntimeError(str(e)) from e
    lid = lesson.key
    cache = chunk_cache_dir(lesson.root)
    tmp_dir = lesson.root / "cache" / "tmp"
    tmp_dir.mkdir(parents=True, exist_ok=True)
    cache.mkdir(parents=True, exist_ok=True)
    ref_wav = tmp_dir / f"{lesson.key}.{p.plan12}.ref.wav"  # the voice bytes the plan keyed, not the live file
    ref_wav.write_bytes(p.ref_bytes)

    speech = p.chunks
    log(f"{sum(s.kind == 'chapter' for s in p.steps)} sections, {len(speech)} chunks")
    emit("lesson_start", lesson=lid, total_chunks=len(speech))
    sections: dict[str, str] = {}  # chunk key -> its section title
    positions: dict[str, list[int]] = {}  # chunk key -> its positions in plan order (a text can repeat)
    section = ""
    n = 0
    for step in p.steps:
        if step.kind == "chapter":
            section = step.title
        elif step.kind == "speech":
            n += 1
            sections.setdefault(step.key, section)
            positions.setdefault(step.key, []).append(n)
    committed = 0
    try:
        def done(step: Step, wav: Path, cached: bool) -> None:
            nonlocal committed
            samples, chunk_sr = read_wav(wav)
            for index in positions[step.key]:
                committed += 1
                emit("chunk", lesson=lid, index=index, committed=committed, total=len(speech), cached=cached,
                     section=sections[step.key], seconds_audio=round(len(samples) / chunk_sr, 2))

        def start(step: Step) -> None:
            log(f"chunk {positions[step.key][0]}/{len(speech)} [{sections[step.key]}]")

        render_chunks(lesson, p, speech, ref_wav, cache, tmp_dir, log, on_done=done, on_start=start,
                      on_retry=lambda step, attempt, wer: emit(
                          "retry", lesson=lid, index=positions[step.key][0], attempt=attempt, wer=round(wer, 3)))

        asm = assemble(p, cache)
        full = tmp_dir / f"{lesson.key}.{p.plan12}.full.wav"
        write_wav(full, asm.samples, asm.sr)
        emit("encoding", lesson=lid)
        out = audio_path(lesson, p)
        out.parent.mkdir(parents=True, exist_ok=True)
        tmp_mp3 = tmp_dir / f"{lesson.key}.{p.plan12}.mp3"  # another directory: never matches episodes/<key>.*.mp3
        _encode(full, tmp_mp3, asm.chapters, asm.total, p)
        tmp_mp3.replace(out)
        for old in episode_files(lesson):
            if old != out:
                old.unlink()
        full.unlink(missing_ok=True)
    finally:
        ref_wav.unlink(missing_ok=True)
    log(f"{asm.total / 60:.1f} min of audio")
    emit("lesson_done", lesson=lid, audio=str(out.relative_to(lesson.root)),
         minutes=round(asm.total / 60, 2))
    return out


PREVIEW_TEXT = "This is a short preview of how this voice sounds with the current settings."


def preview_voice(root: Path, voice: str, text: str | None = None) -> Path:
    """Render a short sample with the project's TTS settings into build/previews (cached by hash)."""
    from .project import load_config

    cfg = load_config(root).data
    tts = cfg["tts"]
    ref_wav = root / "voices" / f"{voice}.wav"
    ref_txt = ref_wav.with_suffix(".txt")
    if not ref_wav.exists() or not ref_txt.exists():
        raise RuntimeError(f"voice '{voice}' missing: need voices/{voice}.wav and voices/{voice}.txt")
    ref_text = ref_txt.read_text().strip()
    text = text or PREVIEW_TEXT
    engine = engine_for(tts)
    temperature, seed = float(tts.get("temperature", 0.8)), int(tts.get("seed", 7))
    language = cfg.get("language", "English")
    key = chunk_key(engine.identity(), ref_wav.read_bytes(), ref_text, text, temperature, seed, language)
    out = root / cfg.get("build_dir", "build") / "previews" / f"{voice}-{key[:12]}.wav"
    if out.exists():
        return out
    from .jobs import RenderBusy, release, try_acquire

    try:
        try_acquire([f"preview {voice}"])  # one model per machine: a running render keeps it
    except RenderBusy as e:
        raise RuntimeError(f"a render is running ({', '.join(e.lessons) or '?'}); the TTS model is in use, "
                           "try the preview when it has finished") from e
    try:
        got = engine.synthesize([text], Voice(ref_wav, ref_text), Settings(temperature, seed, language))
    finally:
        release()
    write_wav(out, finish_chunk(got[0].audio, got[0].sample_rate), got[0].sample_rate)
    return out


BENCH_SIZES = (1, 2, 4, 8)
BENCH_CHUNKS = 24


def _peak_memory_mb() -> float:
    """Peak resident memory of this process so far, in MB (it never goes down within a process)."""
    import resource
    import sys

    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak / (1024 * 1024 if sys.platform == "darwin" else 1024)  # bytes on macOS, KB on Linux


def bench_lesson(lesson: Lesson, on_row=lambda row: None, sizes=BENCH_SIZES, peak_memory=_peak_memory_mb) -> list[dict]:
    """Synthesize the first chunks of a lesson at each batch size, checked like a render, and measure.

    Takes the render lock without queueing (RuntimeError while a render runs). Every setting writes its chunks
    into its own folder under cache/tmp/bench, never the chunk cache, and the folder is removed afterwards. One
    try per chunk, no retries. Each row: max_batch, chunks, audio_s, synth_s, check_s, audio_per_s (seconds of
    audio per second of synthesis), peak_mb (peak of the process so far: later settings can only add),
    cap_hits and mean_wer;
    `on_row(row)` is called as each setting finishes.
    """
    from .jobs import RenderBusy, release, try_acquire

    try:
        p = plan(lesson)
    except FormatError as e:
        raise RuntimeError(str(e)) from e
    try:
        try_acquire([f"bench {lesson.key}"])
    except RenderBusy as e:
        raise RuntimeError(f"a render is running ({', '.join(e.lessons) or '?'}); bench needs the TTS model, "
                           "try it when the render has finished") from e
    work = lesson.root / "cache" / "tmp" / "bench"
    try:
        shutil.rmtree(work, ignore_errors=True)
        work.mkdir(parents=True)
        ref_wav = work / "ref.wav"
        ref_wav.write_bytes(p.ref_bytes)
        steps = p.chunks[:BENCH_CHUNKS]
        rows = []
        for size in sizes:
            run = work / f"b{size}"
            (run / "tmp").mkdir(parents=True)
            stats: dict = {}
            render_chunks(lesson, p, steps, ref_wav, run / "chunks", run / "tmp", lambda m: None,
                          stats=stats, max_batch=size, retries=0)
            wers = stats.get("wers") or [0.0]
            synth = stats.get("synth_s", 0.0)
            row = {"max_batch": size, "chunks": len({s.key for s in steps}), "audio_s": stats.get("audio_s", 0.0),
                   "synth_s": synth, "check_s": stats.get("check_s", 0.0),
                   "audio_per_s": stats.get("audio_s", 0.0) / synth if synth > 0 else 0.0,
                   "peak_mb": peak_memory(), "cap_hits": stats.get("cap_hits", 0), "mean_wer": sum(wers) / len(wers)}
            rows.append(row)
            on_row(row)
            shutil.rmtree(run, ignore_errors=True)
        return rows
    finally:
        shutil.rmtree(work, ignore_errors=True)
        release()


def _encode(wav: Path, out: Path, chapters, total: float, p: Plan) -> None:
    """WAV -> MP3 with chapters. No ID3 text tags: title, series and artist live only in the feed."""
    esc = lambda s: str(s).replace("\\", "\\\\").replace("=", "\\=").replace(";", "\\;").replace("#", "\\#").replace("\n", " ")  # noqa: E731
    meta = [";FFMETADATA1"]
    for i, (title, start) in enumerate(chapters):
        end = chapters[i + 1][1] if i + 1 < len(chapters) else total
        meta += ["", "[CHAPTER]", "TIMEBASE=1/1000", f"START={int(start * 1000)}", f"END={int(end * 1000)}",
                 f"title={esc(title)}"]
    meta_file = wav.with_suffix(".ffmetadata.txt")
    meta_file.write_text("\n".join(meta) + "\n")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-i", str(meta_file),
           "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
           "-af", f"loudnorm=I={p.loudness}:TP=-1.5:LRA=11", "-ar", "44100",
           "-c:a", "libmp3lame", "-b:a", p.bitrate, "-id3v2_version", "3", str(out)]
    try:
        res = subprocess.run(cmd, capture_output=True, text=True)
    finally:
        meta_file.unlink(missing_ok=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {res.stderr.strip()}")
