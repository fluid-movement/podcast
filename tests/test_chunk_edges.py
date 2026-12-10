"""Chunk edges: peak-relative trimming, fades, truncation detection, number-aware WER. Synthetic signals only."""

from __future__ import annotations

import numpy as np
import pytest

from audio_helpers import tone
from podcasts import plan as plan_mod
from podcasts.audio import apply_fades, ends_voiced, finish_chunk, frame_rms, trim_silence
from podcasts.stt import word_error_rate

SR = 24000


def _burst(ms: float, amp: float = 0.3) -> np.ndarray:
    return (np.sin(np.arange(int(SR * ms / 1000)) / 7) * amp).astype(np.float32)


def _zeros(ms: float) -> np.ndarray:
    return np.zeros(int(SR * ms / 1000), dtype=np.float32)


def test_trim_keeps_a_quiet_decaying_tail():
    # loud word, then a soft decay 30 dB under the peak for 100 ms (above the -40 dB cut, below 0.01 absolute)
    sig = np.concatenate([_zeros(500), _burst(400), _burst(100, 0.3 * 10 ** (-30 / 20) * 0.5), _zeros(1000)])
    assert frame_rms(_burst(100, 0.3 * 10 ** (-30 / 20) * 0.5), SR).max() < 0.01
    out = trim_silence(sig, SR)
    soft_end = (500 + 400 + 100) / 1000 * SR
    assert len(out) >= soft_end - 0.5 * SR + 0.19 * SR  # the soft tail and about 200 ms after it survive


def test_trim_margins_are_about_70_ms_head_and_200_ms_tail():
    sig = np.concatenate([_zeros(1000), _burst(400), _zeros(1000)])
    out = trim_silence(sig, SR)
    ms = len(out) / SR * 1000
    assert 400 + 60 + 190 <= ms <= 400 + 80 + 215
    head = int(np.argmax(np.abs(out) > 0.01)) / SR * 1000
    assert 55 <= head <= 85


def test_trim_keep_ms_sets_both_margins_for_the_voice_reference():
    sig = np.concatenate([_zeros(1000), _burst(400), _zeros(1000)])
    ms = len(trim_silence(sig, SR, keep_ms=120)) / SR * 1000
    assert 400 + 2 * 120 - 20 <= ms <= 400 + 2 * 120 + 20


def test_trim_of_pure_silence_or_empty_input_is_unchanged():
    assert len(trim_silence(_zeros(500), SR)) == len(_zeros(500))
    assert len(trim_silence(np.zeros(0, dtype=np.float32), SR)) == 0


def test_fades_start_and_end_at_zero_and_leave_the_middle_alone():
    sig = np.full(SR, 0.3, dtype=np.float32)
    out = apply_fades(sig, SR)
    assert abs(out[0]) < 0.001 and abs(out[-1]) < 0.001
    assert out[int(SR * 0.5)] == pytest.approx(0.3)
    assert out[int(SR * 0.010)] == pytest.approx(0.3, abs=0.01) and out[-int(SR * 0.040) - 1] == pytest.approx(0.3, abs=0.01)
    assert len(out) == len(sig)


def test_finish_chunk_ends_near_zero_even_when_the_raw_output_ends_loud():
    out = finish_chunk(_burst(800), SR)
    assert abs(out[0]) < 0.003 and abs(out[-1]) < 0.003


def test_ends_voiced_detects_a_cut_off_ending():
    assert ends_voiced(_burst(800), SR)
    assert not ends_voiced(tone(), SR)
    assert not ends_voiced(np.concatenate([_burst(400), _zeros(200)]), SR)


@pytest.mark.parametrize("expected, heard", [
    ("It has sixty four shards.", "It has 64 shards."),
    ("Up to four hundred thousand documents.", "Up to 400 000 documents."),
    ("Up to four hundred thousand documents.", "Up to 400,000 documents."),
    ("The scorer is BM25 here.", "The scorer is B M twenty five here."),
    ("one hundred and five nodes", "105 nodes"),
    ("a data base here", "a database here"),
])
def test_wer_treats_number_and_compound_spellings_as_equal(expected, heard):
    assert word_error_rate(expected, heard) == 0.0
    assert word_error_rate(heard, expected) == 0.0


@pytest.mark.parametrize("expected, heard", [
    ("It has sixty four shards.", "It has 65 shards."),
    ("It has sixty four shards.", "It has shards."),
    ("The scorer is BM25 here.", "The scorer is BM 52 here."),
    ("a b c", "a c"),
])
def test_wer_still_counts_different_or_missing_words(expected, heard):
    assert word_error_rate(expected, heard) > 0


def test_chunk_key_includes_the_processing_version(monkeypatch):
    args = ("m", b"ref", "ref text", "Hello.", 0.8, 7, "English")
    before = plan_mod.chunk_key(*args)
    monkeypatch.setattr(plan_mod, "CHUNK_PROCESSING", plan_mod.CHUNK_PROCESSING + "x")
    assert plan_mod.chunk_key(*args) != before
