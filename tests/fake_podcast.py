"""`podcast` with TTS, Whisper and ffmpeg mocked; each chunk sleeps PODCAST_FAKE_SLEEP seconds."""

import os
import subprocess
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_helpers import tone  # noqa: E402

from engine_helpers import FakeEngine  # noqa: E402
from podcasts import engines
from podcasts import render as render_mod
from podcasts.cli import app


def fake_synth(text, ref_wav, ref_text, temperature, seed, language):
    if os.environ.get("PODCAST_FAKE_CHILD"):  # stands in for ffmpeg: a child of the render
        child = subprocess.Popen(["sleep", "60"])
        open(os.environ["PODCAST_FAKE_CHILD"], "w").write(str(child.pid))
    time.sleep(float(os.environ.get("PODCAST_FAKE_SLEEP", "0")))
    return tone(12000), 24000


_engine = FakeEngine()
_engine.behavior = fake_synth
engines.register(engines.DEFAULT_ENGINE, lambda tts: _engine)
render_mod.transcribe = lambda path, model_id=None: "x"
render_mod.word_error_rate = lambda expected, heard: 0.0
render_mod._encode = lambda wav, out, *a, **k: (out.parent.mkdir(parents=True, exist_ok=True),
                                                out.write_bytes(b"mp3"))
os.environ["PODCAST_NO_AWAKE"] = "1"
sys.argv[0] = "podcast"
app()
