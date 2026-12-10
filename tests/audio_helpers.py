"""Place fake MP3s where a render for the lesson's current plan would."""

from __future__ import annotations

from podcasts.plan import audio_path, episode_files, plan
from podcasts.project import Lesson


def put_audio(lesson: Lesson, data: bytes) -> None:
    """Write `data` as the lesson's MP3 for its current plan, replacing any other MP3 of the lesson."""
    out = audio_path(lesson, plan(lesson))
    for old in episode_files(lesson):
        old.unlink()
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.parent.parent / "cache" / f"{out.name}.tmp"
    tmp.parent.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(data)
    tmp.replace(out)


def drop_audio(lesson: Lesson) -> None:
    for old in episode_files(lesson):
        old.unlink()


def tone(n: int = 12000, tail: int = 2400, silence: int = 1200, amp: float = 0.3) -> "np.ndarray":
    """A synthetic voiced signal that decays over `tail` samples, then `silence` zeros: a clean ending."""
    import numpy as np

    sig = np.sin(np.arange(n) / 20).astype(np.float32) * amp
    sig[n - silence - tail:n - silence] *= np.linspace(1.0, 0.0, tail, dtype=np.float32) ** 2
    sig[n - silence:] = 0
    return sig
