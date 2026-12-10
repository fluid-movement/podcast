"""Small mono WAV helpers (16-bit PCM via the standard library)."""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np


def read_wav(path: Path) -> tuple[np.ndarray, int]:
    """Return float32 mono samples in [-1, 1] and the sample rate."""
    with wave.open(str(path), "rb") as w:
        sr, ch, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width == 2:
        data = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 4:
        data = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"{path}: unsupported sample width {width}")
    if ch > 1:
        data = data.reshape(-1, ch).mean(axis=1)
    return data, sr


def write_wav(path: Path, samples: np.ndarray, sr: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(np.asarray(samples, dtype=np.float32), -1.0, 1.0) * 32767).astype("<i2")
    tmp = path.with_suffix(".tmp.wav")
    with wave.open(str(tmp), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    tmp.replace(path)  # atomic, so a crash never leaves a half-written cache entry


def frame_rms(samples: np.ndarray, sr: int, frame_ms: int = 20) -> np.ndarray:
    n = max(1, int(sr * frame_ms / 1000))
    usable = len(samples) // n * n
    if usable == 0:
        return np.zeros(0)
    return np.sqrt((samples[:usable].reshape(-1, n) ** 2).mean(axis=1))


def _peak_threshold(rms: np.ndarray, rel_db: float, floor: float) -> float:
    return max(floor, float(rms.max()) * 10 ** (rel_db / 20))


def trim_silence(samples: np.ndarray, sr: int, keep_ms: int | None = None, head_ms: int = 70,
                 tail_ms: int = 200, rel_db: float = -40.0, floor: float = 0.002) -> np.ndarray:
    """Cut leading/trailing silence, keeping margins so words are not clipped.

    Silence is judged against the clip's own loudest frame (`rel_db` below it, never below the absolute
    `floor`), so the quiet decay of a final word counts as speech. `keep_ms` sets both margins at once.
    """
    rms = frame_rms(samples, sr)
    if len(rms) == 0:
        return samples
    voiced = np.where(rms > _peak_threshold(rms, rel_db, floor))[0]
    if len(voiced) == 0:
        return samples
    n = int(sr * 0.02)
    head = int(sr * (head_ms if keep_ms is None else keep_ms) / 1000)
    tail = int(sr * (tail_ms if keep_ms is None else keep_ms) / 1000)
    start = max(0, voiced[0] * n - head)
    end = min(len(samples), (voiced[-1] + 1) * n + tail)
    return samples[start:end]


def apply_fades(samples: np.ndarray, sr: int, in_ms: int = 10, out_ms: int = 40) -> np.ndarray:
    """Raised-cosine fade-in and fade-out, so a chunk never starts or ends on a click."""
    out = np.array(samples, dtype=np.float32)
    for ms, head in ((in_ms, True), (out_ms, False)):
        n = min(int(sr * ms / 1000), len(out))
        if n == 0:
            continue
        ramp = (0.5 - 0.5 * np.cos(np.pi * (np.arange(n) + 0.5) / n)).astype(np.float32)
        if head:
            out[:n] *= ramp
        else:
            out[len(out) - n:] *= ramp[::-1]
    return out


def finish_chunk(samples: np.ndarray, sr: int) -> np.ndarray:
    """The processing every synthesised chunk gets (bump plan.CHUNK_PROCESSING when this changes)."""
    return apply_fades(trim_silence(samples, sr), sr)


def ends_voiced(samples: np.ndarray, sr: int, tail_ms: int = 35, rel_db: float = -30.0,
                floor: float = 0.002) -> bool:
    """True when the raw output stops while still loud: its last `tail_ms` is voiced relative to its peak."""
    rms = frame_rms(samples, sr)
    n = int(sr * tail_ms / 1000)
    if len(rms) == 0 or len(samples) < n:
        return False
    tail = float(np.sqrt((samples[-n:].astype(np.float64) ** 2).mean()))
    return tail > _peak_threshold(rms, rel_db, floor)
