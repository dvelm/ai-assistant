"""Pipeline di streaming: frame audio → VAD → segmenti → parziali/finali.

Due thread, con responsabilità separate:

* **analysis** — consuma i frame, decide dove inizia e finisce un turno, accoda i job.
* **decode** — esegue faster-whisper. I finali hanno priorità sui parziali, e i
  parziali in coda vengono sostituiti dall'ultimo: se il decode è più lento
  dell'intervallo, si aggiorna meno spesso invece di accumulare ritardo.

La cattura audio non viene mai bloccata dal decode: ``feed_frame`` scrive solo in coda.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
import wave
from collections import deque
from pathlib import Path
from typing import Callable

import numpy as np

from .asr import AsrEngine
from .vad import FRAME_SAMPLES, SAMPLE_RATE, build_vad

log = logging.getLogger(__name__)

FRAME_MS = 1000.0 * FRAME_SAMPLES / SAMPLE_RATE  # 32 ms


class StreamingPipeline:
    def __init__(
        self,
        asr: AsrEngine,
        settings,
        emit: Callable[[dict], None],
        on_final: Callable[[dict], None] | None = None,
        models_dir: Path | None = None,
        emit_stats: bool = True,
    ) -> None:
        self.asr = asr
        self.settings = settings
        self._emit_raw = emit
        self.on_final = on_final
        self.models_dir = models_dir
        self.emit_stats = emit_stats

        self._frames: queue.Queue = queue.Queue(maxsize=512)
        self._running = threading.Event()
        self._threads: list[threading.Thread] = []

        self._jobs_lock = threading.Condition()
        self._final_jobs: deque[dict] = deque()
        self._partial_job: dict | None = None
        self._partial_busy = False
        self._jobs_running = False

        self._vad = None
        self._vad_key: tuple | None = None
        self._stats_lock = threading.Lock()
        self.stats = {
            "segments": 0,
            "words": 0,
            "avg_final_ms": 0.0,
            "avg_rtf": 0.0,
            "last_partial_ms": 0.0,
        }
        self._seg_counter = 0
        self._speech_total_s = 0.0
        self.source_label = "mic"

    # ------------------------------------------------------------------ public
    def configure(self, settings) -> None:
        self.settings = settings
        key = (settings.vad_backend, round(float(settings.vad_threshold), 3))
        if self._vad is None or key != self._vad_key:
            self._vad = build_vad(settings.vad_backend, settings.vad_threshold, self.models_dir or Path("."))
            self._vad_key = key

    def start(self) -> None:
        if self._running.is_set():
            return
        self.configure(self.settings)
        self._running.set()
        with self._jobs_lock:
            self._jobs_running = True
        self._threads = [
            threading.Thread(target=self._analysis_loop, name="pipeline-analysis", daemon=True),
            threading.Thread(target=self._decode_loop, name="pipeline-decode", daemon=True),
        ]
        for t in self._threads:
            t.start()

    def stop(self) -> None:
        if not self._running.is_set():
            return
        self._running.clear()
        try:
            self._frames.put_nowait(None)  # type: ignore[arg-type]
        except queue.Full:
            pass
        # prima l'analysis (che può ancora accodare il finale di flush), poi il decode
        for t in list(self._threads):
            if t.name == "pipeline-analysis":
                t.join(timeout=4.0)
        with self._jobs_lock:
            self._jobs_running = False
            self._jobs_lock.notify_all()
        for t in list(self._threads):
            if t.name != "pipeline-analysis":
                t.join(timeout=8.0)
        self._threads.clear()

    def feed_frame(self, frame_i16: np.ndarray) -> None:
        if not self._running.is_set():
            return
        try:
            self._frames.put_nowait(frame_i16)
        except queue.Full:
            # audio in ritardo: buttiamo il frame più vecchio, non accumuliamo latenza
            try:
                self._frames.get_nowait()
                self._frames.put_nowait(frame_i16)
            except (queue.Empty, queue.Full):
                pass

    def feed_wav(self, path: str | Path, speed: float = 8.0, realtime: bool = False) -> int:
        """Invia un WAV 16 kHz mono nella pipeline. Usato da demo e test."""
        with wave.open(str(path), "rb") as wf:
            if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
                raise ValueError("servono WAV mono 16 bit")
            pcm = np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)
        chunk = FRAME_SAMPLES
        step = FRAME_MS / 1000.0 / max(speed, 0.001)
        sent = 0
        for i in range(0, len(pcm) - chunk + 1, chunk):
            if not self._running.is_set():
                break
            self.feed_frame(pcm[i : i + chunk].copy())
            sent += 1
            if realtime:
                time.sleep(step if speed > 1 else FRAME_MS / 1000.0)
        return sent

    # ------------------------------------------------------------------ events
    def _emit(self, event: dict) -> None:
        try:
            self._emit_raw(event)
        except Exception as exc:  # noqa: BLE001
            log.exception("emit fallito: %s", exc)

    def _emit_partial(self, seg_id: int, text: str, audio_s: float) -> None:
        if not text:
            return
        self._emit(
            {
                "type": "partial",
                "seg": seg_id,
                "channel": self.source_label,
                "text": text,
                "t": round(time.time(), 3),
                "audio_s": round(audio_s, 2),
            }
        )

    def _emit_final(self, seg_id: int, result, speaker: str, latency_ms: int) -> None:
        event = {
            "type": "final",
            "seg": seg_id,
            "channel": self.source_label,
            "text": result.text,
            "speaker": speaker,
            "duration_s": round(result.audio_s, 2),
            "rtf": round(result.rtf, 3),
            "asr_ms": int(result.elapsed_s * 1000),
            "latency_ms": latency_ms,
            "language": result.language,
            "t": round(time.time(), 3),
        }
        self._emit(event)
        self._bump_stats(result, latency_ms)
        if self.on_final and result.text:
            try:
                self.on_final(event)
            except Exception as exc:  # noqa: BLE001
                log.exception("on_final ha sollevato: %s", exc)

    def _bump_stats(self, result, latency_ms: int) -> None:
        with self._stats_lock:
            n = self.stats["segments"] + 1
            self.stats["segments"] = n
            self.stats["words"] += len(result.text.split())
            self.stats["avg_final_ms"] = (
                self.stats["avg_final_ms"] * (n - 1) + latency_ms
            ) / n
            self.stats["avg_rtf"] = (self.stats["avg_rtf"] * (n - 1) + result.rtf) / n
        if self.emit_stats:
            self._emit({"type": "stats", **self.stats})

    # ------------------------------------------------------------------ loops
    def _analysis_loop(self) -> None:
        pre_roll: deque[np.ndarray] = deque(maxlen=max(1, int(self.settings.pre_roll_ms / FRAME_MS)))
        segment: list[np.ndarray] = []
        in_speech = False
        silence_frames = 0
        speech_frames = 0
        seg_id = 0
        last_partial_frames = 0
        speech_end_ts = 0.0
        vad = self._vad

        while True:
            frame = self._frames.get()
            if frame is None or not self._running.is_set():
                # flush dell'eventuale turno in corso
                if in_speech and speech_frames * FRAME_MS >= self.settings.min_speech_ms:
                    self._queue_final(seg_id, segment, 0, speech_end_ts or time.perf_counter())
                break

            s = self.settings
            if vad is None:
                break
            speech, _score = vad.decide(frame)

            if not in_speech:
                pre_roll.append(frame)
                if not speech:
                    continue
                in_speech = True
                segment = list(pre_roll)
                speech_frames = 1
                silence_frames = 0
                last_partial_frames = 0
                speech_end_ts = time.perf_counter()
            else:
                segment.append(frame)
                if speech:
                    speech_frames += 1
                    silence_frames = 0
                    speech_end_ts = time.perf_counter()
                else:
                    silence_frames += 1

            total_frames = len(segment)
            total_ms = total_frames * FRAME_MS

            # --- fine turno
            if (
                silence_frames * FRAME_MS >= s.end_silence_ms
                and speech_frames * FRAME_MS >= s.min_speech_ms
            ):
                self._queue_final(seg_id, segment, silence_frames, speech_end_ts)
                seg_id += 1
                tail = segment[-max(1, int(120 / FRAME_MS)) :]
                pre_roll = deque(tail, maxlen=max(1, int(s.pre_roll_ms / FRAME_MS)))
                segment = []
                in_speech = False
                silence_frames = 0
                speech_frames = 0
                vad.reset()
                continue

            # --- turno troppo lungo: chiudiamo e ripartiamo
            if total_ms >= s.max_segment_s * 1000:
                self._queue_final(seg_id, segment, silence_frames, speech_end_ts)
                seg_id += 1
                segment = []
                in_speech = False
                silence_frames = 0
                speech_frames = 0
                vad.reset()
                continue

            # --- parziale
            partial_gap_frames = max(1, int(s.partial_interval_ms / FRAME_MS))
            if (
                speech
                and speech_frames * FRAME_MS >= 320
                and total_frames - last_partial_frames >= partial_gap_frames
            ):
                last_partial_frames = total_frames
                audio = np.concatenate(segment).astype(np.float32) / 32768.0
                # il parziale è solo un'anteprima: oltre 8 s si decode la coda,
                # così il costo resta basso e il finale non aspetta troppo.
                window = int(8.0 * SAMPLE_RATE)
                if audio.size > window:
                    audio = audio[-window:]
                self._queue_partial({"kind": "partial", "seg": seg_id, "audio": audio})

    def _queue_final(self, seg_id: int, segment: list[np.ndarray], silence_frames: int, speech_end_ts: float) -> None:
        if not segment:
            return
        # taglia solo la coda di silenzio oltre 120 ms: contare i frame di parlato
        # (invece della posizione) taglierebbe le parole dopo una pausa interna.
        drop = max(0, silence_frames - int(120 / FRAME_MS))
        keep = len(segment) - drop
        if keep < 1:
            keep = len(segment)
        audio = np.concatenate(segment[:keep]).astype(np.float32) / 32768.0
        with self._jobs_lock:
            self._final_jobs.append(
                {
                    "kind": "final",
                    "seg": seg_id,
                    "audio": audio,
                    "speech_end_ts": speech_end_ts,
                    "speaker": self._speaker_label(),
                }
            )
            self._partial_job = None  # un finale invalida il parziale in coda
            self._jobs_lock.notify_all()

    def _queue_partial(self, job: dict) -> None:
        with self._jobs_lock:
            # un finale in attesa vale più di un parziale, e non accodiamo se il
            # decode è già impegnato: si accumulerebbe solo ritardo.
            if self._final_jobs or self._partial_busy:
                return
            self._partial_job = job
            self._jobs_lock.notify_all()

    def _decode_loop(self) -> None:
        while True:
            with self._jobs_lock:
                while not self._final_jobs and self._partial_job is None and self._jobs_running:
                    self._jobs_lock.wait(timeout=0.25)
                if not self._jobs_running and not self._final_jobs and self._partial_job is None:
                    return
                if self._final_jobs:
                    job = self._final_jobs.popleft()
                else:
                    job = self._partial_job
                    self._partial_job = None

            try:
                if job["kind"] == "final":
                    result = self.asr.transcribe(
                        job["audio"], self.settings, beam_size=self.settings.beam_final
                    )
                    # latenza reale: dal silenzio di fine turno al testo a schermo
                    latency_ms = int((time.perf_counter() - job["speech_end_ts"]) * 1000)
                    self._emit_final(job["seg"], result, job["speaker"], max(0, latency_ms))
                else:
                    self._partial_busy = True
                    try:
                        t0 = time.perf_counter()
                        result = self.asr.transcribe(job["audio"], self.settings, beam_size=1)
                        took_ms = int((time.perf_counter() - t0) * 1000)
                        with self._stats_lock:
                            self.stats["last_partial_ms"] = took_ms
                        self._emit_partial(job["seg"], result.text, job["audio"].size / SAMPLE_RATE)
                    finally:
                        self._partial_busy = False
                    # se il parziale è costato più dell'intervallo, rallentiamo il prossimo
                    if took_ms > self.settings.partial_interval_ms:
                        time.sleep(min(0.4, took_ms / 1000.0 * 0.3))
            except Exception as exc:  # noqa: BLE001
                log.exception("decode fallito")
                self._emit({"type": "error", "scope": "asr", "message": str(exc)})

    def _speaker_label(self) -> str:
        if self.source_label == "system":
            return "Cliente"
        if self.source_label == "both":
            return "Chiamata"
        return "Operatore"
