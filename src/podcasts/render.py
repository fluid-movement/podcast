"""Script -> chunk audio (cached, Whisper-checked) -> MP3 with chapters."""

from __future__ import annotations

import json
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


def render_chunk(lesson: Lesson, p: Plan, step: Step, ref_wav: Path, cache: Path, tmp_dir: Path, log,
                 info: dict | None = None, on_retry=None) -> Path:
    """Produce one planned chunk (or reuse the cache), retrying with new seeds until Whisper agrees.

    The chunk is stored under `step.key` only, which the plan computed from the same voice bytes
    `ref_wav` holds. A stored chunk is never rewritten. `info["cached"]` tells whether the cache was used;
    `on_retry(attempt, wer)` is called each time a try misses the WER target and another one follows.
    """
    info = info if info is not None else {}
    chk = lesson.config.get("check", {})
    key, text = step.key, step.text
    out = cache / f"{key}.wav"
    info["cached"] = out.exists()
    if out.exists():
        return out

    stt_model = chk.get("stt_model", DEFAULT_STT)
    max_wer = float(chk.get("max_wer", 0.12))
    retries = int(chk.get("retries", 2))
    engine = engine_for(lesson.config["tts"])
    voice = Voice(ref_wav, p.ref_text)
    best: tuple[tuple, float, bool, Path] | None = None
    cap_factor = 1
    for attempt in range(retries + 1):
        t0 = time.time()
        got = engine.synthesize([text], voice, Settings(p.temperature, p.seed + attempt, p.language, cap_factor))
        if len(got) != 1:
            raise RuntimeError(f"engine returned {len(got)} results for 1 text")
        audio, sr, hit_cap = got[0].audio, got[0].sample_rate, got[0].hit_cap
        if not len(audio):
            raise RuntimeError("TTS returned no audio")
        cand = tmp_dir / f"{key}.try{attempt}.wav"
        clean = not ends_voiced(audio, sr)  # judged on the raw output: trimming would hide a cut-off
        write_wav(cand, finish_chunk(audio, sr), sr)
        heard = transcribe(cand, stt_model) if max_wer < 1 else text
        wer = word_error_rate(text, heard)
        log(f"  chunk {key[:6]} try {attempt + 1}: {len(audio) / sr:4.1f}s audio in {time.time() - t0:4.1f}s, "
            f"WER {wer:.2f}"
            + ("" if clean else ", ends cut off") + (", hit the token cap" if hit_cap else ""))
        over = wer > max_wer
        clean = clean and not hit_cap  # a take stopped at the token cap is cut off, whatever its last samples are
        # no cap hit + meets WER + clean end, then meets WER, then lowest WER
        rank = (hit_cap, over, False if over else not clean, wer)
        if best is None or rank < best[0]:
            best = (rank, wer, clean, cand)
        if hit_cap:
            cap_factor *= CAP_RAISE  # the retry gets a higher cap
        if not over and clean:
            break
        if over:
            log(f"    heard: {heard[:160]}")
        if on_retry and attempt < retries:
            on_retry(attempt + 1, wer)
    assert best is not None
    _, best_wer, best_clean, best_path = best
    if best_wer > max_wer:
        log(f"  ! chunk {key[:6]} still at WER {best_wer:.2f} after {retries + 1} tries; keeping the best")
    elif not best_clean:
        log(f"  ! chunk {key[:6]} still ends cut off after {retries + 1} tries; keeping the best")
    cache.mkdir(parents=True, exist_ok=True)
    _write_atomic(cache / f"{key}.json", json.dumps({"text": text, "wer": round(best_wer, 3), "clean_end": best_clean}))
    best_path.replace(out)  # the wav appears last: a cached wav always has its json
    for leftover in tmp_dir.glob(f"{key}.try*.wav"):
        leftover.unlink()
    return out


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
    section = ""
    committed = 0
    try:
        for step in p.steps:
            if step.kind == "chapter":
                section = step.title
            elif step.kind == "speech":
                index = committed + 1  # position: chunks are rendered in plan order today
                log(f"chunk {index}/{len(speech)} [{section}]")
                info: dict = {}
                wav = render_chunk(lesson, p, step, ref_wav, cache, tmp_dir, log, info,
                                   on_retry=lambda attempt, wer, n=index: emit(
                                       "retry", lesson=lid, index=n, attempt=attempt, wer=round(wer, 3)))
                committed += 1
                samples, chunk_sr = read_wav(wav)
                emit("chunk", lesson=lid, index=index, committed=committed, total=len(speech),
                     cached=info["cached"], section=section, seconds_audio=round(len(samples) / chunk_sr, 2))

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
