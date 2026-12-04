"""Whisper transcription (MLX) and word error rate, for checking rendered speech."""

from __future__ import annotations

import re
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

DEFAULT_STT = "mlx-community/whisper-large-v3-turbo-asr-fp16"


@lru_cache(maxsize=2)
def _model(model_id: str):
    from mlx_audio.stt import load

    return load(model_id)


def transcribe(path: Path, model_id: str = DEFAULT_STT) -> str:
    return _model(model_id).generate(str(path)).text.strip()


def _words(text: str) -> list[str]:
    text = text.lower().replace("-", " ")
    return re.findall(r"[a-z0-9']+", text)


def word_error_rate(expected: str, heard: str) -> float:
    """Edit distance over words / expected word count (0 = perfect)."""
    ref, hyp = _words(expected), _words(heard)
    if not ref:
        return 0.0 if not hyp else 1.0
    errors = 0
    for op, i1, i2, j1, j2 in SequenceMatcher(a=ref, b=hyp, autojunk=False).get_opcodes():
        if op != "equal":
            errors += max(i2 - i1, j2 - j1)
    return errors / len(ref)
