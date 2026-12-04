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


def trim_silence(samples: np.ndarray, sr: int, keep_ms: int = 60, threshold: float = 0.01) -> np.ndarray:
    """Cut leading/trailing silence, keeping a short margin so words aren't clipped."""
    rms = frame_rms(samples, sr)
    voiced = np.where(rms > threshold)[0]
    if len(voiced) == 0:
        return samples
    n = int(sr * 0.02)
    keep = int(sr * keep_ms / 1000)
    start = max(0, voiced[0] * n - keep)
    end = min(len(samples), (voiced[-1] + 1) * n + keep)
    return samples[start:end]
