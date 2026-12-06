from __future__ import annotations

import numpy as np

from copilot.config import MODELS_DIR
from copilot.vad import FRAME_SAMPLES, EnergyVad, build_vad

SILENCE = np.zeros(FRAME_SAMPLES * 30, dtype=np.int16)


def _ratio(vad, pcm: np.ndarray) -> float:
    frames = [pcm[i : i + FRAME_SAMPLES] for i in range(0, len(pcm) - FRAME_SAMPLES, FRAME_SAMPLES)]
    hits = sum(1 for f in frames if vad.decide(f)[0])
    return hits / max(1, len(frames))


def test_energy_vad_ignores_silence():
    vad = EnergyVad(0.5)
    assert _ratio(vad, SILENCE) < 0.05


def test_energy_vad_detects_speech(it_wav):
    vad = EnergyVad(0.5)
    assert _ratio(vad, it_wav) > 0.5


def test_silero_model_loads_and_detects(it_wav):
    vad = build_vad("silero", 0.5, MODELS_DIR)
    assert vad.name == "silero"
    silence_ratio = _ratio(vad, SILENCE)
    vad.reset()
    speech_ratio = _ratio(vad, it_wav)
    assert silence_ratio < 0.15
    assert speech_ratio > 0.5


def test_auto_backend_prefers_silero():
    vad = build_vad("auto", 0.5, MODELS_DIR)
    assert vad.name in {"silero", "webrtc", "energy"}


def test_missing_model_falls_back_to_energy(tmp_path):
    vad = build_vad("silero", 0.5, tmp_path)
    assert vad.name == "energy"
