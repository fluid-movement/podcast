"""The TTS engine interface and its registry.

An engine is one adapter module plus config: `tts.engine` names it (default `qwen3-mlx`). The render
process holds one engine and calls `synthesize` with a list of texts that share one voice and settings.
`identity()` names everything about the engine that shapes audio; it is part of every chunk key.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

from ..project import FormatError

DEFAULT_ENGINE = "qwen3-mlx"


class EngineUnavailable(FormatError):
    """The engine cannot name itself or run (unknown engine, model not downloaded): a problem, not a crash."""


@dataclass(frozen=True)
class Voice:
    wav: Path   # the reference clip (the bytes the plan keyed)
    text: str   # its transcript


@dataclass(frozen=True)
class Settings:
    temperature: float
    seed: int       # nominal for batch engines that cannot seed items; a retry changes it
    language: str
    cap_factor: int = 1  # multiplies the engine's token cap; render raises it after a hit_cap


@dataclass(frozen=True)
class Result:
    audio: np.ndarray
    sample_rate: int
    hit_cap: bool = False  # the engine stopped this item at its token cap: the audio may be cut off


class Engine:
    name = ""

    def identity(self) -> str:
        """Everything about the engine that shapes audio. Raises EngineUnavailable when it cannot tell."""
        raise NotImplementedError

    def synthesize(self, texts: list[str], voice: Voice, settings: Settings) -> list[Result]:
        """One result per text, in order, for any number of texts (one included)."""
        raise NotImplementedError

    def download(self) -> None:
        """Fetch what the engine needs once, so that identity() and synthesize() work offline."""


ENGINES: dict[str, Callable[[dict], Engine]] = {}  # name -> factory(tts config) -> Engine


def register(name: str, factory: Callable[[dict], Engine]) -> None:
    ENGINES[name] = factory


def _qwen3_mlx(tts: dict) -> Engine:
    from .qwen3_mlx import Qwen3MlxEngine

    return Qwen3MlxEngine(tts["model"])


register(DEFAULT_ENGINE, _qwen3_mlx)


def engine_for(tts: dict) -> Engine:
    """The engine `tts.engine` names (default qwen3-mlx), built from the tts config block."""
    name = tts.get("engine") or DEFAULT_ENGINE
    factory = ENGINES.get(name)
    if factory is None:
        raise EngineUnavailable(f"tts.engine '{name}' is unknown (available: {', '.join(sorted(ENGINES))})")
    return factory(tts)
