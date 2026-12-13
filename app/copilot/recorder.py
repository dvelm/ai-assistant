"""Registrazione continua della chiamata: un WAV per sorgente, senza buchi.

La cattura audio gira sempre, ma fino a ieri i campioni vivevano solo nella coda
del VAD: nulla restava su disco. Qui ogni frame consegnato dalla cattura viene
scritto in coda e un thread dedicato lo salva in WAV 16 kHz mono.

Un file per sorgente (``operatore``, ``cliente`` o ``mix``) e rotazione ogni N
minuti: la registrazione non si interrompe mai e non cresce in un unico file
impossibile da gestire. La scrittura sta fuori dal percorso del VAD/ASR, quindi
un disco lento non aggiunge latenza alla trascrizione.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import wave
from datetime import datetime
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

SAMPLE_RATE = 16000
_FRAME_BYTES = 2


class ContinuousRecorder:
    """Scrive i frame int16 in WAV, un file per sorgente, con rotazione."""

    def __init__(
        self,
        folder: str | Path,
        segment_minutes: float = 10.0,
        header_refresh_s: float = 5.0,
    ) -> None:
        self.folder = Path(folder)
        self.segment_minutes = max(0.001, float(segment_minutes))
        self.header_refresh_s = max(0.0, float(header_refresh_s))
        self.session_dir = self.folder / datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        self._queue: queue.Queue = queue.Queue(maxsize=2048)
        self._thread: threading.Thread | None = None
        self._running = threading.Event()
        self._handles: dict[str, wave.Wave_write] = {}
        self._paths: dict[str, Path] = {}
        self._frames: dict[str, int] = {}
        self._rotations: dict[str, int] = {}
        self._bytes: dict[str, int] = {}
        self.dropped = 0
        self.started_at: float | None = None
        self.last_error: str | None = None
        self._last_patch = 0.0

    # ------------------------------------------------------------------ public
    def start(self) -> None:
        if self._running.is_set():
            return
        self.session_dir.mkdir(parents=True, exist_ok=True)
        self._running.set()
        self.started_at = time.time()
        self._thread = threading.Thread(target=self._loop, name="audio-recorder", daemon=True)
        self._thread.start()
        log.info("registrazione continua in %s (file da %s min)", self.session_dir, self.segment_minutes)

    def write(self, source: str, frame_i16: np.ndarray) -> None:
        if not self._running.is_set():
            return
        frame = np.ascontiguousarray(frame_i16, dtype=np.int16).reshape(-1)
        if not frame.size:
            return
        try:
            self._queue.put_nowait((source, frame))
        except queue.Full:
            # meglio perdere un frame che bloccare la cattura; il contatore lo dice
            self.dropped += 1

    def close(self) -> None:
        if not self._running.is_set():
            return
        self._running.clear()
        try:
            self._queue.put_nowait(None)
        except queue.Full:
            pass
        if self._thread:
            self._thread.join(timeout=6.0)
        self._thread = None
        self._close_all()

    def status(self) -> dict:
        files = []
        for source, path in self._paths.items():
            frames = self._frames.get(source, 0)
            files.append(
                {
                    "source": source,
                    "path": str(path),
                    "seconds": round(frames / SAMPLE_RATE, 1),
                    "bytes": self._bytes.get(source, 0),
                }
            )
        return {
            "enabled": True,
            "running": self._running.is_set(),
            "folder": str(self.session_dir),
            "files": files,
            "dropped": self.dropped,
            "error": self.last_error,
        }

    # ------------------------------------------------------------------ writer
    def _loop(self) -> None:
        while True:
            try:
                item = self._queue.get(timeout=0.5)
            except queue.Empty:
                if not self._running.is_set():
                    return
                continue
            if item is None:
                return
            source, frame = item
            try:
                self._write(source, frame)
            except Exception as exc:  # noqa: BLE001
                self.last_error = str(exc)
                log.exception("scrittura registrazione fallita")

    def _write(self, source: str, frame: np.ndarray) -> None:
        handle = self._handles.get(source)
        limit = int(self.segment_minutes * 60 * SAMPLE_RATE)
        if handle is None or self._frames.get(source, 0) >= limit:
            self._rotate(source)
            handle = self._handles[source]
        handle.writeframes(frame.tobytes())
        self._frames[source] = self._frames.get(source, 0) + frame.size
        self._bytes[source] = self._bytes.get(source, 0) + frame.size * _FRAME_BYTES
        if self.header_refresh_s and time.monotonic() - self._last_patch >= self.header_refresh_s:
            self._refresh_headers()

    def _rotate(self, source: str) -> None:
        self._close_source(source)
        index = self._rotations.get(source, 0) + 1
        suffix = "" if index == 1 else f"-{index}"
        path = self.session_dir / f"{source}{suffix}.wav"
        handle = wave.open(str(path), "wb")
        handle.setnchannels(1)
        handle.setsampwidth(_FRAME_BYTES)
        handle.setframerate(SAMPLE_RATE)
        self._handles[source] = handle
        self._paths[source] = path
        self._rotations[source] = index
        self._frames[source] = 0

    def _refresh_headers(self) -> None:
        """Aggiorna su disco le dimensioni dei WAV aperti.

        Se il processo viene ucciso, il file resta leggibile fino all'ultimo
        aggiornamento invece di avere un header con dimensioni a zero.
        """
        self._last_patch = time.monotonic()
        for source, handle in list(self._handles.items()):
            try:
                handle._patchheader()  # noqa: SLF001 - unica API che aggiorna i contatori
                handle._file.flush()  # noqa: SLF001
            except Exception:  # noqa: BLE001
                log.debug("aggiornamento header WAV %s fallito", source, exc_info=True)

    def _close_source(self, source: str) -> None:
        handle = self._handles.pop(source, None)
        if handle is None:
            return
        try:
            handle.close()
        except Exception:  # noqa: BLE001
            log.debug("chiusura WAV %s fallita", source, exc_info=True)

    def _close_all(self) -> None:
        for source in list(self._handles):
            self._close_source(source)
