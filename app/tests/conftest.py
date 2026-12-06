from __future__ import annotations

import sys
import wave
from pathlib import Path

import numpy as np
import pytest

APP_DIR = Path(__file__).resolve().parent.parent
FIXTURES = Path(__file__).resolve().parent / "fixtures"
sys.path.insert(0, str(APP_DIR))


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        assert wf.getnchannels() == 1
        assert wf.getsampwidth() == 2
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)


@pytest.fixture(scope="session")
def it_wav() -> np.ndarray:
    return read_wav(FIXTURES / "it_question.wav")


@pytest.fixture(scope="session")
def en_wav() -> np.ndarray:
    return read_wav(FIXTURES / "en_question.wav")


@pytest.fixture()
def settings(tmp_path):
    from copilot.config import Settings

    s = Settings()
    s.model = "tiny"
    s.cpu_threads = 4
    s.llm_debounce_ms = 0
    return s
