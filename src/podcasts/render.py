"""Script -> chunk audio (cached, Whisper-checked) -> MP3 with chapters."""

from __future__ import annotations

import json
import subprocess
import time
from functools import lru_cache
from pathlib import Path

import numpy as np

from .audio import read_wav, trim_silence, write_wav
from .project import Lesson, apply_pronunciations, parse_script, render_hash, sha
from .stt import DEFAULT_STT, transcribe, word_error_rate


@lru_cache(maxsize=1)
def _tts(model_id: str):
    from mlx_audio.tts.utils import load_model

    return load_model(model_id)


def _synth(model_id: str, text: str, ref_wav: Path, ref_text: str, temperature: float, seed: int,
           language: str):
    import mlx.core as mx

    mx.random.seed(seed)
    parts, sr = [], 24000
    for res in _tts(model_id).generate(text=text, ref_audio=str(ref_wav), ref_text=ref_text,
                                       temperature=temperature, lang_code=language, verbose=False):
        parts.append(np.array(res.audio, dtype=np.float32))
        sr = res.sample_rate
    if not parts:
        raise RuntimeError("TTS returned no audio")
    return np.concatenate(parts), sr


def render_chunk(lesson: Lesson, text: str, cache: Path, log, info: dict | None = None,
                 on_retry=None) -> Path:
    """Render one chunk (or reuse the cache), retrying with new seeds until Whisper agrees.

    `info["cached"]` tells the caller whether the cache was used; `on_retry(attempt, wer)` is called
    each time a try misses the WER target and another one follows.
    """
    info = info if info is not None else {}
    tts, chk = lesson.config["tts"], lesson.config.get("check", {})
    voice = lesson.config["voice"]
    ref_wav = lesson.root / "voices" / f"{voice}.wav"
    ref_text = ref_wav.with_suffix(".txt").read_text().strip()
    model_id = tts["model"]
    key = sha(model_id, ref_wav.read_bytes(), ref_text, text, str(tts.get("temperature")), str(tts.get("seed")))
    out = cache / f"{key}.wav"
    info["cached"] = out.exists()
    if out.exists():
        return out

    stt_model = chk.get("stt_model", DEFAULT_STT)
    max_wer = float(chk.get("max_wer", 0.12))
    retries = int(chk.get("retries", 2))
    best: tuple[float, Path] | None = None
    for attempt in range(retries + 1):
        seed = int(tts.get("seed", 7)) + attempt
        t0 = time.time()
        audio, sr = _synth(model_id, text, ref_wav, ref_text, float(tts.get("temperature", 0.8)), seed,
                           lesson.config.get("language", "English"))
        cand = cache / f"{key}.try{attempt}.wav"
        write_wav(cand, trim_silence(audio, sr), sr)
        heard = transcribe(cand, stt_model) if max_wer < 1 else text
        wer = word_error_rate(text, heard)
        log(f"  chunk {key[:6]} try {attempt + 1}: {len(audio) / sr:4.1f}s audio in {time.time() - t0:4.1f}s, "
            f"WER {wer:.2f}")
        if best is None or wer < best[0]:
            best = (wer, cand)
        if wer <= max_wer:
            break
        log(f"    heard: {heard[:160]}")
        if on_retry and attempt < retries:
            on_retry(attempt + 1, wer)
    assert best is not None
    if best[0] > max_wer:
        log(f"  ! chunk {key[:6]} still at WER {best[0]:.2f} after {retries + 1} tries; keeping the best")
    best[1].replace(out)
    for leftover in cache.glob(f"{key}.try*.wav"):
        leftover.unlink()
    (cache / f"{key}.json").write_text(json.dumps({"text": text, "wer": round(best[0], 3)}))
    return out


def render_lesson(lesson: Lesson, log=print, emit=None) -> Path:
    """Render a lesson. `emit(event, **fields)` receives progress events for front ends."""
    emit = emit or (lambda event, **fields: None)
    stamp = render_hash(lesson)  # the inputs this render reads; an edit during the render stays outdated
    tts, audio_cfg = lesson.config["tts"], lesson.config.get("audio", {})
    sections, problems = parse_script(lesson.script_path.read_text(), int(tts.get("max_chunk_chars", 450)))
    if problems:
        raise RuntimeError("script format problems: " + "; ".join(problems))
    table = lesson.pronunciations()
    cache = lesson.build_dir / "chunks"
    cache.mkdir(parents=True, exist_ok=True)

    speech = [seg for sec in sections for seg in sec.segments if seg.kind == "speech"]
    log(f"{len(sections)} sections, {len(speech)} chunks")
    emit("lesson_start", lesson=lesson.slug, total_chunks=len(speech))
    sr = None
    pieces: list[np.ndarray] = []
    chapters: list[tuple[str, float]] = []
    pause = lambda s: np.zeros(int((sr or 24000) * s), dtype=np.float32)  # noqa: E731
    elapsed = 0.0
    done = 0
    for si, sec in enumerate(sections):
        if si > 0:
            pieces.append(pause(audio_cfg.get("section_pause", 1.6)))
            elapsed += audio_cfg.get("section_pause", 1.6)
        chapters.append((sec.title, elapsed))
        for gi, seg in enumerate(sec.segments):
            if seg.kind == "pause":
                pieces.append(pause(seg.seconds))
                elapsed += seg.seconds
                continue
            done += 1
            log(f"chunk {done}/{len(speech)} [{sec.title}]")
            info: dict = {}
            wav = render_chunk(lesson, apply_pronunciations(seg.text, table), cache, log, info,
                               on_retry=lambda attempt, wer, n=done: emit(
                                   "retry", lesson=lesson.slug, index=n, attempt=attempt, wer=round(wer, 3)))
            samples, chunk_sr = read_wav(wav)
            emit("chunk", lesson=lesson.slug, index=done, total=len(speech), cached=info["cached"], section=sec.title,
                 seconds_audio=round(len(samples) / chunk_sr, 2))
            if sr is None:
                sr = chunk_sr
            pieces.append(samples)
            elapsed += len(samples) / sr
            last = gi == len(sec.segments) - 1
            if not last:
                gap = audio_cfg.get("paragraph_pause", 0.7) if seg.paragraph_end else audio_cfg.get("sentence_pause", 0.25)
                pieces.append(pause(gap))
                elapsed += gap

    full = lesson.build_dir / "full.wav"
    write_wav(full, np.concatenate(pieces), sr or 24000)
    out = lesson.out_path
    emit("encoding", lesson=lesson.slug)
    _encode(full, out, lesson, chapters, elapsed, audio_cfg)
    (lesson.build_dir / "rendered.hash").write_text(stamp)
    log(f"{elapsed / 60:.1f} min of audio")
    emit("lesson_done", lesson=lesson.slug, audio=str(out.relative_to(lesson.root)),
         minutes=round(elapsed / 60, 2))
    return out


PREVIEW_TEXT = "This is a short preview of how this voice sounds with the current settings."


def preview_voice(root: Path, voice: str, text: str | None = None) -> Path:
    """Render a short sample with the project's TTS settings into build/previews (cached by hash)."""
    import yaml

    from .project import CONFIG_NAME

    cfg = yaml.safe_load((root / CONFIG_NAME).read_text()) or {}
    tts = cfg.get("tts", {})
    ref_wav = root / "voices" / f"{voice}.wav"
    ref_txt = ref_wav.with_suffix(".txt")
    if not ref_wav.exists() or not ref_txt.exists():
        raise RuntimeError(f"voice '{voice}' missing: need voices/{voice}.wav and voices/{voice}.txt")
    ref_text = ref_txt.read_text().strip()
    text = text or PREVIEW_TEXT
    model_id = tts["model"]
    temperature, seed = float(tts.get("temperature", 0.8)), int(tts.get("seed", 7))
    language = cfg.get("language", "English")
    key = sha(model_id, ref_wav.read_bytes(), ref_text, text, str(temperature), str(seed), language)
    out = root / cfg.get("build_dir", "build") / "previews" / f"{voice}-{key[:12]}.wav"
    if out.exists():
        return out
    audio, sr = _synth(model_id, text, ref_wav, ref_text, temperature, seed, language)
    write_wav(out, trim_silence(audio, sr), sr)
    return out


def _encode(wav: Path, out: Path, lesson: Lesson, chapters, total: float, cfg: dict) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    esc = lambda s: str(s).replace("\\", "\\\\").replace("=", "\\=").replace(";", "\\;").replace("#", "\\#").replace("\n", " ")  # noqa: E731
    meta = [";FFMETADATA1", f"title={esc(lesson.title)}", f"album={esc(lesson.series)}",
            f"artist={esc(cfg.get('artist', 'Audio Lessons'))}", "genre=Podcast"]
    if lesson.meta.get("episode"):
        meta.append(f"track={lesson.meta['episode']}")
    for i, (title, start) in enumerate(chapters):
        end = chapters[i + 1][1] if i + 1 < len(chapters) else total
        meta += ["", "[CHAPTER]", "TIMEBASE=1/1000", f"START={int(start * 1000)}", f"END={int(end * 1000)}",
                 f"title={esc(title)}"]
    meta_file = wav.with_name("ffmetadata.txt")
    meta_file.write_text("\n".join(meta) + "\n")
    tmp = out.with_suffix(".tmp.mp3")
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-i", str(wav), "-i", str(meta_file),
           "-map", "0:a", "-map_metadata", "1", "-map_chapters", "1",
           "-af", f"loudnorm=I={cfg.get('loudness', -16)}:TP=-1.5:LRA=11", "-ar", "44100",
           "-c:a", "libmp3lame", "-b:a", str(cfg.get("bitrate", "128k")), "-id3v2_version", "3", str(tmp)]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"ffmpeg failed: {res.stderr.strip()}")
    tmp.replace(out)
