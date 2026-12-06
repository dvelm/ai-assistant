"""Motore di trascrizione: faster-whisper (CTranslate2), caricato in modo lazy.

Un solo modello per processo. Il decode gira su un thread dedicato della pipeline,
quindi qui non serve altra concorrenza: un lock protegge comunque il modello.
"""

from __future__ import annotations

import logging
import re
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

import numpy as np

log = logging.getLogger(__name__)

# Alias "parlati" -> nomi accettati da faster-whisper
MODEL_ALIASES = {"large-v3-turbo": "turbo"}

MODEL_SIZES_MB = {
    "tiny": 75,
    "base": 145,
    "small": 484,
    "medium": 1530,
    "turbo": 1620,
    "large-v3": 3090,
}

# Frasi che Whisper produce sul silenzio o su audio musicale: non sono trascrizione.
HALLUCINATIONS = (
    "sottotitoli e revisione a cura di",
    "sottotitoli creati dalla comunità",
    "sottotitoli a cura di",
    "grazie per aver guardato",
    "iscriviti al canale",
    "amara.org",
    "subtitles by",
    "subtitled by",
    "thanks for watching",
    "thank you for watching",
    "please subscribe",
    "www.",
    "http",
)

# Errori tipici su nomi di prodotto detti al telefono: correzione deterministica
# dopo il decode (Whisper non conosce i nomi commerciali e li spezza).
TERM_FIXES = (
    (re.compile(r"\b(?:apple\s*care|pulcare|applecare)\s*(?:plus|\+)\b", re.I), "AppleCare Plus"),
    (re.compile(r"\b(?:apple\s*care|pulcare|applecare)\b", re.I), "AppleCare"),
    (re.compile(r"\bmicro\s*soft\b", re.I), "Microsoft"),
)


def _correct_terms(text: str) -> str:
    for pattern, replacement in TERM_FIXES:
        text = pattern.sub(replacement, text)
    return text


@dataclass
class AsrResult:
    text: str
    language: str
    audio_s: float
    elapsed_s: float
    rtf: float
    avg_logprob: float | None = None

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "language": self.language,
            "audio_s": round(self.audio_s, 2),
            "elapsed_s": round(self.elapsed_s, 3),
            "rtf": round(self.rtf, 3),
            "avg_logprob": None if self.avg_logprob is None else round(self.avg_logprob, 3),
        }


def _looks_like_hallucination(text: str) -> bool:
    low = text.lower().strip(" .…-")
    if not low:
        return True
    if len(low) <= 1 and not low.isalnum():
        return True
    return any(h in low for h in HALLUCINATIONS)


def _dedupe_repeats(text: str, max_repeat: int = 4) -> str:
    """Whisper ogni tanto entra in loop su una frase: la tagliamo."""
    words = text.split()
    if len(words) < 8:
        return text
    for n in range(1, 7):
        # cerca n-grammi ripetuti consecutivamente
        for start in range(0, max(0, len(words) - n * max_repeat)):
            gram = words[start : start + n]
            if len(gram) < n:
                break
            count = 1
            idx = start + n
            while words[idx : idx + n] == gram:
                count += 1
                idx += n
            if count > max_repeat:
                return " ".join(words[: start + n * max_repeat])
    return text


class AsrEngine:
    def __init__(self, models_dir: Path | None = None) -> None:
        self.models_dir = Path(models_dir) if models_dir else None
        self._model = None
        self._lock = threading.Lock()
        self._load_lock = threading.Lock()
        self.loaded_key: tuple | None = None
        self.status = "idle"  # idle | loading | ready | error
        self.last_error: str | None = None
        self._progress: Callable[[str], None] | None = None

    # ------------------------------------------------------------------ loading
    @property
    def is_ready(self) -> bool:
        return self._model is not None

    def ensure_loaded(self, settings, progress: Callable[[str], None] | None = None) -> None:
        alias = MODEL_ALIASES.get(settings.model, settings.model)
        device = settings.device
        if device == "auto":
            device = "cuda" if self._cuda_available() else "cpu"
        compute = settings.compute_type
        if compute == "auto":
            compute = "float16" if device == "cuda" else "int8"
        key = (alias, device, compute, settings.cpu_threads)
        if self._model is not None and self.loaded_key == key:
            return
        with self._load_lock:
            if self._model is not None and self.loaded_key == key:
                return
            self.status = "loading"
            self._progress = progress
            size = MODEL_SIZES_MB.get(alias, 500)
            self._notify(f"carico il modello {alias} ({device}, {compute})…")
            if self._model is None:
                self._notify(f"primo avvio: se il modello non è in cache scarico ~{size} MB")
            try:
                from faster_whisper import WhisperModel

                t0 = time.perf_counter()
                self._model = WhisperModel(
                    alias,
                    device=device,
                    compute_type=compute,
                    cpu_threads=int(settings.cpu_threads),
                    num_workers=1,
                    download_root=str(self.models_dir) if self.models_dir else None,
                )
                self.loaded_key = key
                self.status = "ready"
                self.last_error = None
                self._notify(f"modello pronto in {time.perf_counter() - t0:.1f}s")
            except Exception as exc:  # noqa: BLE001
                self.status = "error"
                self.last_error = str(exc)
                self._model = None
                log.exception("caricamento modello fallito")
                raise RuntimeError(f"modello {alias} non caricabile: {exc}") from exc

    @staticmethod
    def _cuda_available() -> bool:
        try:
            import ctranslate2

            return ctranslate2.get_cuda_device_count() > 0
        except Exception:
            return False

    def _notify(self, message: str) -> None:
        log.info(message)
        if self._progress:
            try:
                self._progress(message)
            except Exception:
                pass

    def warmup(self, settings) -> None:
        self.ensure_loaded(settings)
        silence = np.zeros(int(16000 * 0.6), dtype=np.float32)
        self.transcribe(silence, settings, beam_size=1, allow_empty=True)

    # ------------------------------------------------------------------ decode
    def transcribe(
        self,
        audio_f32: np.ndarray,
        settings,
        beam_size: int | None = None,
        allow_empty: bool = False,
    ) -> AsrResult:
        if self._model is None:
            self.ensure_loaded(settings)

        audio = np.asarray(audio_f32, dtype=np.float32).reshape(-1)
        duration = float(audio.shape[0]) / 16000.0
        if duration < 0.15 and not allow_empty:
            return AsrResult("", settings.language, duration, 0.0, 0.0)

        # Gli hotwords possono far "inventare" una parola a Whisper su audio
        # muto: con un RMS praticamente nullo non ha senso decodificare.
        rms = float(np.sqrt(np.mean(np.square(audio)))) if audio.size else 0.0
        if rms < 0.0012 and not allow_empty:
            return AsrResult("", settings.language, duration, 0.0, 0.0)

        language = None if settings.language == "auto" else settings.language
        beam = int(beam_size if beam_size is not None else settings.beam_final)
        hotwords = (settings.hotwords or "").strip() or None

        t0 = time.perf_counter()
        with self._lock:
            segments, info = self._model.transcribe(
                audio,
                language=language,
                beam_size=max(1, beam),
                vad_filter=False,
                condition_on_previous_text=False,
                without_timestamps=True,
                temperature=0.0,
                compression_ratio_threshold=2.4,
                no_speech_threshold=0.6,
                log_prob_threshold=-1.0,
                hotwords=hotwords,
            )
            texts: list[str] = []
            logprobs: list[float] = []
            for seg in segments:
                piece = (seg.text or "").strip()
                if piece:
                    texts.append(piece)
                if getattr(seg, "avg_logprob", None) is not None:
                    logprobs.append(float(seg.avg_logprob))
        elapsed = time.perf_counter() - t0

        text = " ".join(texts).strip()
        if settings.filter_hallucinations and _looks_like_hallucination(text):
            text = ""
        text = _dedupe_repeats(text)
        text = _correct_terms(text)

        return AsrResult(
            text=text,
            language=getattr(info, "language", settings.language) or settings.language,
            audio_s=duration,
            elapsed_s=elapsed,
            rtf=(elapsed / duration) if duration > 0 else 0.0,
            avg_logprob=(sum(logprobs) / len(logprobs)) if logprobs else None,
        )
