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
