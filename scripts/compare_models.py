"""Render one sample text with every voice of one TTS model into out/<model-key>/<voice>.wav.

Usage: uv run python scripts/compare_models.py <model-key> [text-file]
Existing outputs are skipped, so the run can be resumed.
"""

import glob
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "out"

# Voice descriptions shared by every "voice design" model, so they compare like for like.
DESIGNED = {
    "lecturer_male": "A calm, warm American man in his forties, a university lecturer with a clear, "
    "friendly voice, speaking at a relaxed, engaging pace.",
    "lecturer_female": "A confident, warm American woman in her thirties, an experienced teacher with "
    "a clear, articulate and engaging voice.",
    "british_narrator": "A thoughtful British man with a deep, smooth voice, like a documentary narrator, "
    "unhurried and precise.",
}


def qwen_speakers(model):
    cfg = getattr(model, "config", None)
    talker = getattr(cfg, "talker_config", None)
    spk = getattr(talker, "spk_id", None) if talker is not None else None
    if isinstance(talker, dict):
        spk = talker.get("spk_id")
    return sorted(spk) if spk else ["vivian", "serena", "ryan", "aiden", "eric", "dylan", "uncle_fu"]


def vibevoice_rt_voices(model_id):
    from huggingface_hub import snapshot_download

    path = snapshot_download(model_id)
    names = sorted(Path(p).stem for p in glob.glob(f"{path}/voices/*.safetensors"))
    english = [n for n in names if n.lower().startswith("en")]
    return english or names


def designed(extra=None):
    return [(name, {"instruct": desc, **(extra or {})}) for name, desc in DESIGNED.items()]


# Variations of the preferred lecturer_male voice, aimed at more expressive delivery (voice tuning).
LECTURER_VARIANTS = {
    "lm_base": DESIGNED["lecturer_male"],
    "lm_expressive": "A calm, warm American man in his forties, a university lecturer who loves his subject. "
    "Clear, friendly voice with lively, varied intonation; he stresses key technical terms and slows down "
    "slightly for important points.",
    "lm_storyteller": "A warm, engaging American man in his forties who explains technical ideas like a great "
    "storyteller: natural rhythm, expressive emphasis, brief pauses before key ideas, a hint of enthusiasm.",
    "lm_mentor": "A relaxed, confident American senior engineer in his forties mentoring a colleague one on one. "
    "Conversational and warm, emphasises the words that carry the meaning, rising curiosity on questions.",
    "lm_radio": "A smooth, articulate American male radio presenter in his forties presenting a science "
    "programme: rich, clear voice, dynamic intonation, crisp emphasis on key words, unhurried pace.",
}

# key -> (model id, function returning [(voice_name, kwargs)] given the loaded model)
MODELS = {
    "qwen3-customvoice": (
        "mlx-community/Qwen3-TTS-12Hz-1.7B-CustomVoice-bf16",
        lambda m: [(s, {"voice": s, "lang_code": "English"}) for s in qwen_speakers(m)],
    ),
    "qwen3-voicedesign": (
        "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16",
        lambda m: designed({"lang_code": "English"}),
    ),
    "qwen3-lecturer-variants": (
        "mlx-community/Qwen3-TTS-12Hz-1.7B-VoiceDesign-bf16",
        lambda m: [(name, {"instruct": desc, "lang_code": "English"}) for name, desc in LECTURER_VARIANTS.items()],
    ),
    "breeze-tts-2": ("mlx-community/Breeze-TTS-2-mlx", lambda m: designed({"cfg_scale": 4})),
    "voxcpm2": ("mlx-community/VoxCPM2-bf16", lambda m: designed()),
    "chatterbox": (
        "mlx-community/Chatterbox-TTS-fp16",
        # This MLX build ships no default voice: clone the project's reference voice instead.
        lambda m: [
            ("cloned_lecturer_male", {"ref_audio": str(ROOT / "voices/lecturer_male.wav"),
                                      "ref_text": (ROOT / "voices/lecturer_male.txt").read_text().strip()}),
            ("cloned_lecturer_male_expressive", {"ref_audio": str(ROOT / "voices/lecturer_male.wav"),
                                                 "ref_text": (ROOT / "voices/lecturer_male.txt").read_text().strip(),
                                                 "exaggeration": 0.7}),
        ],
    ),
    "chatterbox-turbo": ("mlx-community/Chatterbox-Turbo-TTS-fp16", lambda m: [("default", {})]),
    "higgs-audio-v3": (
        "bosonai/higgs-audio-v3-tts-4b",
        lambda m: [(f"smart_voice_{i}", {"temperature": 1.0, "max_tokens": 4096}) for i in (1, 2)],
    ),
    "dia": (
        "mlx-community/Dia-1.6B-fp16",
        lambda m: [(f"random_voice_{i}", {"text_prefix": "[S1] "}) for i in (1, 2)],
    ),
    "vibevoice-realtime": (
        "mlx-community/VibeVoice-Realtime-0.5B-fp16",
        lambda m: [(v, {"voice": v}) for v in vibevoice_rt_voices("mlx-community/VibeVoice-Realtime-0.5B-fp16")],
    ),
    # Long-form VibeVoice clones a reference voice; reuse the Qwen3 designed voices as references.
    "vibevoice-1.5b": (
        "microsoft/VibeVoice-1.5B",
        lambda m: [
            (f"cloned_{name}", {"voice": str(OUT / "qwen3-voicedesign" / f"{name}.wav")})
            for name in DESIGNED
            if (OUT / "qwen3-voicedesign" / f"{name}.wav").exists()
        ],
    ),
}


def main():
    key = sys.argv[1]
    text = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "samples/elasticsearch.txt").read_text().strip()
    model_id, variants_fn = MODELS[key]
    out_dir = OUT / key
    out_dir.mkdir(parents=True, exist_ok=True)

    from mlx_audio.tts.generate import generate_audio
    from mlx_audio.tts.utils import load_model

    t0 = time.time()
    print(f"[{key}] loading {model_id}", flush=True)
    model = load_model(model_id)
    print(f"[{key}] loaded in {time.time() - t0:.0f}s", flush=True)

    failures = 0
    for name, kwargs in variants_fn(model):
        target = out_dir / f"{name}.wav"
        if target.exists():
            print(f"[{key}] skip {name} (exists)", flush=True)
            continue
        kwargs = dict(kwargs)
        prefix = kwargs.pop("text_prefix", "")
        tmp = Path(tempfile.mkdtemp(dir=out_dir))
        t1 = time.time()
        try:
            generate_audio(
                text=prefix + text,
                model=model,
                output_path=str(tmp),
                file_prefix=name,
                join_audio=True,
                verbose=False,
                **kwargs,
            )
            wavs = sorted(tmp.glob("*.wav"))
            if not wavs:
                raise RuntimeError("no audio written")
            shutil.move(str(wavs[0]), target)
            print(f"[{key}] ok   {name} ({time.time() - t1:.0f}s)", flush=True)
        except Exception:
            failures += 1
            print(f"[{key}] FAIL {name}\n{traceback.format_exc()}", flush=True)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
    main()
