from __future__ import annotations

import os

import numpy as np
import pytest

from copilot.asr import AsrEngine
from copilot.config import MODELS_DIR

pytestmark = pytest.mark.skipif(
    os.environ.get("COPILOT_SKIP_ASR") == "1", reason="COPILOT_SKIP_ASR=1"
)


def _run(settings, pcm, language):
    settings.language = language
    engine = AsrEngine(models_dir=MODELS_DIR)
    audio = pcm.astype(np.float32) / 32768.0
    return engine, engine.transcribe(audio, settings, beam_size=1)


def test_transcribe_italian(settings, it_wav):
    engine, result = _run(settings, it_wav, "it")
    text = result.text.lower()
    print(f"\nIT [{result.elapsed_s:.2f}s, RTF {result.rtf:.2f}] → {result.text}")
    assert engine.is_ready
    assert len(result.text.split()) >= 6, result.text
    assert any(word in text for word in ("ordine", "scarpe", "arrivat", "controllare", "buongiorno")), text
    assert result.rtf < 2.0


def test_transcribe_english(settings, en_wav):
    _engine, result = _run(settings, en_wav, "en")
    text = result.text.lower()
    print(f"\nEN [{result.elapsed_s:.2f}s, RTF {result.rtf:.2f}] → {result.text}")
    assert len(result.text.split()) >= 6, result.text
    assert any(word in text for word in ("charged", "invoice", "refund", "subscription", "twice")), text


def test_empty_audio_returns_empty_text(settings):
    engine = AsrEngine(models_dir=MODELS_DIR)
    result = engine.transcribe(np.zeros(16000 * 3, dtype=np.float32), settings)
    assert result.text == ""
