"""Voice activity detection.

Tre backend, in ordine di preferenza:

* ``silero``  — modello ONNX v5 incluso in ``app/models`` (deterministico, ~0,2 ms/frame).
* ``webrtc``  — ``webrtcvad`` se installato (leggero, aggressivo).
* ``energy``  — soglia adattiva sul rumore di fondo, sempre disponibile.

L'interfaccia è una sola: ``decide(frame_int16) -> (is_speech, score)`` con frame da
512 campioni a 16 kHz (32 ms), che è anche il frame usato dal resto della pipeline.
"""

from __future__ import annotations

import logging
import math
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

FRAME_SAMPLES = 512
SAMPLE_RATE = 16000


class BaseVad:
    name = "base"

    def reset(self) -> None:  # pragma: no cover - override
        pass

    def decide(self, frame_i16: np.ndarray) -> tuple[bool, float]:
        raise NotImplementedError


class EnergyVad(BaseVad):
    """Soglia adattiva: il rumore di fondo viene stimato a ogni frame di silenzio."""

    name = "energy"

    def __init__(self, threshold: float = 0.5, min_rms: float = 0.0035) -> None:
        # threshold 0..1 -> moltiplicatore 1.6..5.5 sul rumore di fondo
        self.multiplier = 1.6 + (5.5 - 1.6) * float(threshold)
        self.min_rms = min_rms
        self.floor = 0.002
        self._speaking = False

    def reset(self) -> None:
        self.floor = 0.002
        self._speaking = False

    def decide(self, frame_i16: np.ndarray) -> tuple[bool, float]:
        x = frame_i16.astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(np.square(x))) + 1e-9)
        threshold = max(self.min_rms, self.floor * self.multiplier)
        speaking = rms > threshold
        if speaking:
            score = min(1.0, rms / (threshold + 1e-9) * 0.5)
        else:
            score = min(1.0, rms / (threshold + 1e-9) * 0.5)
            # il rumore di fondo si aggiorna solo quando non parliamo (o dopo un po')
            if not self._speaking or rms < self.floor * 1.2:
                self.floor = 0.97 * self.floor + 0.03 * rms
        self._speaking = speaking
        return speaking, score


class SileroVad(BaseVad):
    """Silero VAD v5 via onnxruntime, senza torch.

    Lo stato interno viene azzerato dopo una pausa, così il modello non si "porta
    dietro" la probabilità di parlato della frase precedente.
    """

    name = "silero"

    def __init__(self, model_path: Path, threshold: float = 0.5) -> None:
        import onnxruntime as ort  # import locale: pesa ~2 s all'avvio

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 1
        opts.inter_op_num_threads = 1
        opts.log_severity_level = 3
        self.session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
        self.input_names = {i.name for i in self.session.get_inputs()}
        self.threshold = float(threshold)
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        # Silero v5 lavora su 512 campioni + 64 di contesto (576 totali): senza
        # contesto la probabilità resta vicina a zero anche sul parlato.
        self._context = np.zeros((1, 64), dtype=np.float32)
        self._last_prob = 0.0
        self._v5 = "state" in self.input_names
        self._v4 = {"h", "c"}.issubset(self.input_names)
        if not (self._v5 or self._v4):
            raise RuntimeError(f"modello Silero non riconosciuto: input {sorted(self.input_names)}")

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)
        self._context = np.zeros((1, 64), dtype=np.float32)
        self._last_prob = 0.0

    def decide(self, frame_i16: np.ndarray) -> tuple[bool, float]:
        x = frame_i16.astype(np.float32) / 32768.0
        if x.shape[0] < FRAME_SAMPLES:
            x = np.pad(x, (0, FRAME_SAMPLES - x.shape[0]))
        elif x.shape[0] > FRAME_SAMPLES:
            x = x[-FRAME_SAMPLES:]
        x = x.reshape(1, -1)

        if self._v5:
            inp = np.concatenate([self._context, x], axis=1).astype(np.float32)
            self._context = inp[:, -64:].copy()
            feeds = {
                "input": inp,
                "state": self._state,
                "sr": np.array(SAMPLE_RATE, dtype=np.int64),
            }
            out, state = self.session.run(None, feeds)
            self._state = state
            prob = float(np.asarray(out).reshape(-1)[0])
        else:  # v4: h/c + sr
            feeds = {"input": x, "h": self._state, "c": self._state, "sr": np.array(SAMPLE_RATE, dtype=np.int64)}
            out, h, c = self.session.run(None, feeds)
            self._state = h
            prob = float(np.asarray(out).reshape(-1)[0])

        self._last_prob = prob
        return prob >= self.threshold, prob


class WebrtcVad(BaseVad):
    name = "webrtc"

    def __init__(self, threshold: float = 0.5) -> None:
        import webrtcvad

        mode = 3 if threshold >= 0.66 else 2 if threshold >= 0.33 else 1
        self._vad = webrtcvad.Vad(mode)
        self._buf = np.zeros(0, dtype=np.int16)

    def decide(self, frame_i16: np.ndarray) -> tuple[bool, float]:
        # webrtcvad accetta 10/20/30 ms: usiamo 30 ms (480 campioni)
        chunk = frame_i16[-480:].astype(np.int16)
        if chunk.shape[0] < 480:
            chunk = np.pad(chunk, (480 - chunk.shape[0], 0))
        try:
            speech = self._vad.is_speech(chunk.tobytes(), SAMPLE_RATE)
        except Exception:
            speech = False
        return bool(speech), 1.0 if speech else 0.0


def build_vad(backend: str, threshold: float, models_dir: Path) -> BaseVad:
    """Costruisce il VAD richiesto, con fallback silenzioso a energy."""
    model_path = Path(models_dir) / "silero_vad.onnx"
    order: list[str]
    if backend == "silero":
        order = ["silero", "energy"]
    elif backend == "energy":
        order = ["energy"]
    else:
        order = ["silero", "webrtc", "energy"]

    for candidate in order:
        try:
            if candidate == "silero":
                if not model_path.exists():
                    raise FileNotFoundError(model_path)
                return SileroVad(model_path, threshold)
            if candidate == "webrtc":
                return WebrtcVad(threshold)
            return EnergyVad(threshold)
        except Exception as exc:  # noqa: BLE001 - il fallback è il comportamento voluto
            log.warning("VAD %s non disponibile (%s), provo il successivo", candidate, exc)
    return EnergyVad(threshold)


def frame_rms_db(frame_i16: np.ndarray) -> float:
    x = frame_i16.astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(np.square(x))) + 1e-9)
    return 20.0 * math.log10(max(rms, 1e-6))
