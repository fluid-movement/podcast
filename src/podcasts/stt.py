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


_UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
    "sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split())
         if w != "_"}
_SCALES = {"thousand": 1000, "million": 10**6, "billion": 10**9}


def _number_runs(words: list[str]) -> list[str]:
    """Replace spelled-out English numbers ("sixty four", "four hundred and five") by digits."""
    out: list[str] = []
    total = cur = 0
    last_scale = 10**12
    active = False

    def flush() -> None:
        nonlocal total, cur, last_scale, active
        if active:
            out.append(str(total + cur))
        total = cur = 0
        last_scale = 10**12
        active = False

    for i, w in enumerate(words):
        nxt = words[i + 1] if i + 1 < len(words) else ""
        if w == "and" and active and (nxt in _UNITS or nxt in _TENS) and (cur == 0 or cur % 100 == 0):
            continue  # "one hundred and five"
        low = cur % 100
        if w in _UNITS:
            ok = low == 0 or (w in _UNITS and _UNITS[w] < 10 and low >= 20 and low % 10 == 0)
            if not ok:
                flush()
            cur += _UNITS[w]
        elif w in _TENS:
            if low != 0:
                flush()
            cur += _TENS[w]
        elif w == "hundred" and active and 0 < cur < 10:
            cur *= 100
        elif w in _SCALES and active and cur > 0 and _SCALES[w] < last_scale:
            total += cur * _SCALES[w]
            cur = 0
            last_scale = _SCALES[w]
        else:
            flush()
            out.append(w)
            continue
        active = True
    flush()
    return out


def _words(text: str) -> list[str]:
    """Lowercased words with numbers as digits, "BM25" split into letters and digits, single letters joined."""
    text = text.lower().replace("-", " ")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)  # 400,000
    words = _number_runs(re.findall(r"[a-z]+(?=\d)|\d+|[a-z']+", text))
    merged: list[str] = []
    for w in words:  # "400 000" -> "400000"
        if merged and merged[-1].isdigit() and w.isdigit() and len(w) == 3 and len(merged[-1]) <= 3:
            merged[-1] += w
        else:
            merged.append(w)
    out: list[str] = []
    run: list[str] = []
    for w in merged + [""]:  # "b m" -> "bm", so it equals the "bm" of "BM25"
        if len(w) == 1 and w.isalpha() and w not in "ai":  # keep the words "a" and "I" apart
            run.append(w)
            continue
        if run:
            out.append("".join(run) if len(run) > 1 else run[0])
            run = []
        if w:
            out.append(w)
    return out


def word_error_rate(expected: str, heard: str) -> float:
    """Edit distance over words / expected word count (0 = perfect)."""
    ref, hyp = _words(expected), _words(heard)
    if not ref:
        return 0.0 if not hyp else 1.0
    errors = 0
    for op, i1, i2, j1, j2 in SequenceMatcher(a=ref, b=hyp, autojunk=False).get_opcodes():
        if op != "equal" and "".join(ref[i1:i2]) != "".join(hyp[j1:j2]):  # split/joined compound
            errors += max(i2 - i1, j2 - j1)
    return errors / len(ref)
