"""Reference voices: voices/<name>.wav + voices/<name>.txt (exact transcript)."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from .audio import frame_rms, read_wav, trim_silence, write_wav
from .stt import transcribe


def _pauses(samples: np.ndarray, sr: int) -> list[float]:
    """Middles (in seconds) of every pause of at least 200 ms."""
    rms = frame_rms(samples, sr)  # 20 ms frames
    quiet = rms < max(0.01, float(np.percentile(rms, 20)))
    out, run = [], 0
    for i, q in enumerate(list(quiet) + [False]):
        if q:
            run += 1
        elif run:
            if run >= 10:
                out.append((i - run / 2) * 0.02)
            run = 0
    return out


def add_voice(root: Path, name: str, clip: Path, seconds: float = 15.0) -> tuple[Path, Path]:
    """Save the clip, cut at a sentence end near `seconds`, with its exact transcript.

    A reference that stops mid-sentence teaches the clone an unfinished, rising intonation, so
    candidate pauses (closest to the target first) are transcribed until one ends a sentence.
    """
    samples, sr = read_wav(clip)
    wav = root / "voices" / f"{name}.wav"
    total = len(samples) / sr
    candidates = sorted((t for t in _pauses(samples, sr) if seconds * 0.5 <= t <= seconds * 1.7),
                        key=lambda t: abs(t - seconds))
    if total <= seconds * 1.2 or not candidates:
        candidates = [min(total, seconds)]
    # Whisper punctuates a truncated clip as if it ended a sentence, so judge each cut against
    # the transcript of the whole clip: the word before the cut must end a sentence there.
    full_words = transcribe(clip).split()
    text = ""
    for t in candidates[:8]:
        write_wav(wav, trim_silence(samples[: int(t * sr)], sr, keep_ms=120), sr)
        text = transcribe(wav)
        n = len(text.split())
        if 0 < n <= len(full_words) and full_words[n - 1].endswith((".", "?", "!")):
            text = " ".join(full_words[:n])  # take the in-context punctuation
            break
    txt = wav.with_suffix(".txt")
    txt.write_text(text + "\n")
    return wav, txt


def list_voices(root: Path) -> list[tuple[str, float, bool]]:
    out = []
    for wav in sorted((root / "voices").glob("*.wav")):
        samples, sr = read_wav(wav)
        out.append((wav.stem, len(samples) / sr, wav.with_suffix(".txt").exists()))
    return out
