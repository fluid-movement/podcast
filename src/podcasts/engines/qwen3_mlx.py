"""Qwen3-TTS through mlx-audio's static batch path, with one shared reference clip.

Every call goes through `batch_generate`, for any batch size including one: continuous batching refuses a
reference clip, and one path means one generation rule. With a reference clip the library stops each row
at max(75, 6 x text tokens) frames; a row that reaches that is reported as `hit_cap`. A retry raises the
cap through `Settings.cap_factor`.
"""

from __future__ import annotations

import hashlib
import sys
from functools import lru_cache
from importlib import metadata
from pathlib import Path

import numpy as np
from huggingface_hub import snapshot_download

from . import Engine, EngineUnavailable, Result, Settings, Voice

NAME = "qwen3-mlx"
# Part of the identity: change it whenever the way audio is generated here changes.
GENERATION_RULE = "batch_generate/shared-ref/cap=max(75,6*tokens)*factor/max_tokens=8192/hit_cap=token_count>=cap/v1"
MAX_TOKENS = 8192  # the library's own ceiling for a row (its default is 2048); the row cap is far below it
TOKENS_PER_TEXT_TOKEN = 6
MIN_CAP = 75
LIBRARY = "mlx-audio"
# The files that shape audio; others in the model folder (README, tokenizer text files) do not.
REQUIRED = ("config.json", "generation_config.json")


def library_version() -> str:
    return metadata.version(LIBRARY)


@lru_cache(maxsize=64)
def _digest_of(path: str, size: int, mtime_ns: int) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def file_digest(path: Path) -> str:
    """Content hash of a model file. A Hugging Face snapshot file links to a blob named by its hash: use that."""
    if path.is_symlink():
        target = Path(path.resolve())
        if target.parent.name == "blobs":
            return target.name
    st = path.stat()
    return _digest_of(str(path), st.st_size, st.st_mtime_ns)


def hashed_files(folder: Path) -> list[Path]:
    """The model files that shape audio: config, generation_config, weights, and the speech tokenizer."""
    files = [folder / n for n in REQUIRED]
    weights = sorted(folder.glob("*.safetensors"))
    index = folder / "model.safetensors.index.json"
    tok = folder / "speech_tokenizer"
    tok_files = sorted(f for f in tok.glob("*") if f.suffix in (".json", ".safetensors")) if tok.is_dir() else []
    missing = [n for n in REQUIRED if not (folder / n).is_file()]
    if missing or not weights or not any(f.suffix == ".safetensors" for f in tok_files):
        raise EngineUnavailable(f"model files incomplete in {folder} (config.json, generation_config.json, "
                                f"*.safetensors, speech_tokenizer/*.safetensors needed): run `podcast download-model`")
    return files + ([index] if index.is_file() else []) + weights + tok_files


class _CapTokenizer:
    """Shows the library's cap computation a text `factor` times as long; everything else sees the real tokenizer.

    batch_generate computes each row's cap as 6 x len(tokenizer.encode(text)); no argument raises it. Only a
    call made from batch_generate itself is scaled (comprehensions are inlined in Python 3.12), so the text
    encoding of the prompt is untouched.
    """

    def __init__(self, tokenizer, factor: int):
        self._tok, self._factor = tokenizer, factor
        self.lengths: dict[str, int] = {}  # text -> the length batch_generate was shown: what its cap used

    def encode(self, *args, **kwargs):
        ids = self._tok.encode(*args, **kwargs)
        if sys._getframe(1).f_code.co_name == "batch_generate":
            ids = list(ids) * self._factor
            if args and isinstance(args[0], str):
                self.lengths[args[0]] = len(ids)
        return ids

    def __getattr__(self, name):
        return getattr(self._tok, name)


def _load(path: str):
    from mlx_audio.tts.utils import load

    return load(path)


def _seed(seed: int) -> None:
    import mlx.core as mx

    mx.random.seed(seed)


@lru_cache(maxsize=1)
def _model(path: str):
    return _load(path)


class Qwen3MlxEngine(Engine):
    name = NAME

    def __init__(self, model: str):
        self.model_id = model

    def snapshot(self) -> Path:
        """The local model folder, resolved without the network."""
        local = Path(self.model_id).expanduser()
        if local.is_dir():
            return local
        try:
            return Path(snapshot_download(self.model_id, local_files_only=True))
        except Exception as e:
            raise EngineUnavailable(f"model '{self.model_id}' is not downloaded: run `podcast download-model`") from e

    def identity(self) -> str:
        folder = self.snapshot()
        parts = [NAME, f"{LIBRARY}=={library_version()}", GENERATION_RULE]
        parts += [f"{f.relative_to(folder)}={file_digest(f)}" for f in hashed_files(folder)]
        return "\n".join(parts)

    def download(self) -> None:
        from mlx_audio.utils import get_model_path

        get_model_path(self.model_id)

    def synthesize(self, texts: list[str], voice: Voice, settings: Settings) -> list[Result]:
        model = _model(str(self.snapshot()))
        real = model.tokenizer
        _seed(settings.seed)  # nominal: batch_generate cannot seed items
        proxy = _CapTokenizer(real, settings.cap_factor)
        model.tokenizer = proxy
        rows = {}
        try:
            for res in model.batch_generate(texts=texts, ref_audio=str(voice.wav), ref_text=voice.text,
                                            temperature=settings.temperature, lang_code=settings.language,
                                            max_tokens=MAX_TOKENS, verbose=False):
                rows[res.sequence_idx] = res
        finally:
            model.tokenizer = real
        out = []
        for i, text in enumerate(texts):
            # The cap the library applied is the one its encode call saw. If the proxy was never consulted,
            # assume the unscaled cap: a broken proxy then over-reports hit_cap and never hides truncation.
            n = proxy.lengths.get(text, len(real.encode(text)))
            cap = min(MAX_TOKENS, max(MIN_CAP, TOKENS_PER_TEXT_TOKEN * n))
            res = rows.get(i)
            if res is None:
                raise RuntimeError("TTS returned no audio")
            out.append(Result(np.array(res.audio, dtype=np.float32), res.sample_rate, res.token_count >= cap))
        return out
