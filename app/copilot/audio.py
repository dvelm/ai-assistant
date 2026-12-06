"""Cattura audio: microfono, audio di sistema (loopback WASAPI) o mix dei due.

Tutto viene normalizzato a PCM int16 mono 16 kHz in frame da 512 campioni, che è
il formato richiesto da VAD e ASR. La cattura gira su thread dedicati: il callback
di PortAudio non fa altro che copiare i campioni in una coda.
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from dataclasses import dataclass
from typing import Callable

import numpy as np

from .vad import FRAME_SAMPLES, SAMPLE_RATE

log = logging.getLogger(__name__)

TARGET_RATE = SAMPLE_RATE
FRAME_DURATION_S = FRAME_SAMPLES / TARGET_RATE  # 32 ms


@dataclass
class DeviceInfo:
    id: str
    name: str
    kind: str  # "input" | "loopback"
    channels: int = 1
    default_samplerate: float = 48000.0
    hostapi: str = ""
    index: int | None = None
    is_default: bool = False

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "channels": self.channels,
            "default_samplerate": self.default_samplerate,
            "hostapi": self.hostapi,
            "index": self.index,
            "is_default": self.is_default,
        }


def list_devices() -> dict[str, list[dict]]:
    """Elenca ingressi e loopback disponibili, senza mai sollevare eccezioni."""
    inputs: list[DeviceInfo] = []
    loopbacks: list[DeviceInfo] = []

    try:
        import sounddevice as sd

        hostapis = sd.query_hostapis()
        try:
            default_in = sd.default.device[0]
        except Exception:
            default_in = -1
        for idx, dev in enumerate(sd.query_devices()):
            if int(dev.get("max_input_channels", 0)) < 1:
                continue
            api_name = hostapis[dev["hostapi"]]["name"] if dev.get("hostapi") is not None else ""
            # WDM-KS non supporta la lettura bloccante usata qui: non va proposto
            if "WDM-KS" in api_name:
                continue
            inputs.append(
                DeviceInfo(
                    id=f"sd:{idx}",
                    name=str(dev["name"]).strip(),
                    kind="input",
                    channels=int(dev["max_input_channels"]),
                    default_samplerate=float(dev.get("default_samplerate") or 48000),
                    hostapi=str(api_name),
                    index=idx,
                    is_default=(idx == default_in),
                )
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("enumerazione sounddevice fallita: %s", exc)

    try:
        import soundcard as sc

        for mic in sc.all_microphones(include_loopback=True):
            if not getattr(mic, "isloopback", False):
                continue
            loopbacks.append(
                DeviceInfo(
                    id=f"sc:{mic.id}",
                    name=str(mic.name).strip(),
                    kind="loopback",
                    channels=2,
                    hostapi="WASAPI",
                )
            )
    except Exception as exc:  # noqa: BLE001
        log.warning("enumerazione loopback fallita: %s", exc)

    return {
        "inputs": [d.to_dict() for d in inputs],
        "loopbacks": [d.to_dict() for d in loopbacks],
    }


def _to_mono_f32(block: np.ndarray) -> np.ndarray:
    data = np.asarray(block)
    if data.dtype == np.int16:
        data = data.astype(np.float32) / 32768.0
    elif data.dtype == np.int32:
        data = data.astype(np.float32) / 2147483648.0
    elif data.dtype == np.uint8:
        data = (data.astype(np.float32) - 128.0) / 128.0
    else:
        data = data.astype(np.float32)
    if data.ndim > 1:
        data = data.mean(axis=1)
    return np.ascontiguousarray(data, dtype=np.float32)


def _resample(x: np.ndarray, src_rate: int, dst_rate: int = TARGET_RATE) -> np.ndarray:
    if src_rate == dst_rate or x.size == 0:
        return x
    from math import gcd

    from scipy.signal import resample_poly

    g = gcd(int(src_rate), int(dst_rate))
    return resample_poly(x, dst_rate // g, src_rate // g).astype(np.float32)


class _Chunker:
    """Accumula campioni e restituisce frame esatti da 512 campioni."""

    def __init__(self, frame_samples: int = FRAME_SAMPLES) -> None:
        self.frame_samples = frame_samples
        self._buf = np.zeros(0, dtype=np.float32)

    def push(self, samples: np.ndarray) -> list[np.ndarray]:
        if samples.size:
            self._buf = np.concatenate((self._buf, samples))
        frames: list[np.ndarray] = []
        while self._buf.size >= self.frame_samples:
            frames.append(self._buf[: self.frame_samples].copy())
            self._buf = self._buf[self.frame_samples :]
        return frames

    def reset(self) -> None:
        self._buf = np.zeros(0, dtype=np.float32)


class AudioCapture:
    """Avvia la cattura e consegna frame int16 mono 16 kHz a ``on_frame``."""

    def __init__(
        self,
        settings,
        on_frame: Callable[[np.ndarray], None],
        on_level: Callable[[float, float], None] | None = None,
        on_error: Callable[[str], None] | None = None,
        on_status: Callable[[str], None] | None = None,
        on_frame_source: Callable[[np.ndarray, str], None] | None = None,
    ) -> None:
        self.settings = settings
        self.on_frame = on_frame
        # quando c'è, i canali non vengono mixati: il chiamante riceve ogni
        # sorgente separata (operatore e cliente restano distinguibili).
        self.on_frame_source = on_frame_source
        self.on_level = on_level
        self.on_error = on_error
        self.on_status = on_status or (lambda _m: None)
        self._stop = threading.Event()
        self.threads: list[threading.Thread] = []
        self._stream = None
        self._recorder = None
        self._mic_q: queue.Queue = queue.Queue(maxsize=32)
        self._sys_q: queue.Queue = queue.Queue(maxsize=32)
        self._level_counter = 0
        self.active_sources: list[str] = []

    # ------------------------------------------------------------------ public
    def start(self) -> None:
        self._stop.clear()
        source = self.settings.source
        if source in {"mic", "both"}:
            self.threads.append(self._spawn(self._mic_loop, "audio-mic"))
            self.active_sources.append("mic")
        if source in {"system", "both"}:
            self.threads.append(self._spawn(self._sys_loop, "audio-sys"))
            self.active_sources.append("system")
        if source == "both" and self.on_frame_source is None:
            self.threads.append(self._spawn(self._mixer_loop, "audio-mix"))
        if not self.threads:
            raise RuntimeError("nessuna sorgente audio selezionata")
        self.on_status(f"cattura avviata: {', '.join(self.active_sources)}")

    def stop(self) -> None:
        """Ferma la cattura. Gli stream vengono chiusi dal thread che li ha aperti:
        chiuderli da fuori mentre ``read()`` è in corso corrompe l'heap di PortAudio."""
        self._stop.set()
        current = threading.current_thread()
        for t in self.threads:
            if t is not current:
                t.join(timeout=2.5)
        self.threads.clear()
        self.active_sources.clear()

    # ------------------------------------------------------------------ threads
    @staticmethod
    def _spawn(target, name: str) -> threading.Thread:
        t = threading.Thread(target=target, name=name, daemon=True)
        t.start()
        return t

    def _mic_loop(self) -> None:
        try:
            import sounddevice as sd
        except Exception as exc:  # noqa: BLE001
            self._fail(f"sounddevice non disponibile: {exc}")
            return

        device = self.settings.input_device
        rate = TARGET_RATE
        try:
            stream = sd.InputStream(
                device=device,
                channels=1,
                samplerate=TARGET_RATE,
                dtype="int16",
                blocksize=FRAME_SAMPLES,
            )
            stream.start()
        except Exception:
            try:
                info = sd.query_devices(device if device is not None else sd.default.device[0])
                rate = int(float(info.get("default_samplerate") or 48000))
                stream = sd.InputStream(
                    device=device,
                    channels=1,
                    samplerate=rate,
                    dtype="int16",
                    blocksize=max(256, int(rate * FRAME_DURATION_S)),
                )
                stream.start()
                self.on_status(f"microfono a {rate} Hz, ricampionato a 16 kHz")
            except Exception as exc:  # noqa: BLE001
                self._fail(f"microfono non apribile: {exc}")
                return

        self._stream = stream
        chunker = _Chunker()
        try:
            while not self._stop.is_set():
                data, overflowed = stream.read(FRAME_SAMPLES * 2)
                if overflowed:
                    log.debug("overflow sul microfono")
                mono = _to_mono_f32(data)
                mono = _resample(mono, rate)
                for frame in chunker.push(mono):
                    self._deliver(frame, "mic")
        except Exception as exc:  # noqa: BLE001
            if not self._stop.is_set():
                self._fail(f"lettura microfono interrotta: {exc}")
        finally:
            try:
                stream.stop()
            except Exception:
                pass
            try:
                stream.close()
            except Exception:
                pass
            self._stream = None

    def _sys_loop(self) -> None:
        """WASAPI richiede COM inizializzato sul thread che registra."""
        import ctypes

        com_ready = False
        if hasattr(ctypes, "windll"):
            try:
                ctypes.windll.ole32.CoInitializeEx(None, 0x2)  # COINIT_APARTMENTTHREADED
                com_ready = True
            except Exception:
                pass
        try:
            self._sys_loop_inner()
        finally:
            if com_ready:
                try:
                    ctypes.windll.ole32.CoUninitialize()
                except Exception:
                    pass

    def _sys_loop_inner(self) -> None:
        try:
            import soundcard as sc
        except Exception as exc:  # noqa: BLE001
            self._fail(f"soundcard non disponibile: {exc}")
            return

        device_id = self.settings.system_device
        raw_id = device_id[3:] if isinstance(device_id, str) and device_id.startswith("sc:") else device_id
        try:
            if raw_id:
                mic = sc.get_microphone(id=raw_id, include_loopback=True)
            else:
                mic = sc.default_speaker()
            if getattr(mic, "isloopback", False) is False and not raw_id:
                mic = sc.get_microphone(id=str(mic.id), include_loopback=True)
        except Exception as exc:  # noqa: BLE001
            self._fail(f"loopback non disponibile: {exc}")
            return

        chunker = _Chunker()
        for rate in (TARGET_RATE, 48000):
            try:
                recorder = mic.recorder(samplerate=rate, channels=1, blocksize=FRAME_SAMPLES)
                break
            except Exception as exc:  # noqa: BLE001
                log.debug("loopback a %s Hz non apribile: %s", rate, exc)
                recorder = None
        if recorder is None:
            self._fail("loopback: nessun sample rate supportato")
            return

        self._recorder = recorder
        self.on_status(f"audio di sistema: {mic.name} @ {rate} Hz")
        try:
            with recorder:
                while not self._stop.is_set():
                    block = recorder.record(numframes=FRAME_SAMPLES)
                    mono = _to_mono_f32(block)
                    mono = _resample(mono, rate)
                    for frame in chunker.push(mono):
                        self._deliver(frame, "system")
        except Exception as exc:  # noqa: BLE001
            if not self._stop.is_set():
                self._fail(f"lettura audio di sistema interrotta: {exc}")
        finally:
            self._recorder = None

    def _mixer_loop(self) -> None:
        next_tick = time.perf_counter()
        while not self._stop.is_set():
            mic = self._pop_latest(self._mic_q)
            sysb = self._pop_latest(self._sys_q)
            if mic is None and sysb is None:
                time.sleep(0.004)
                continue
            if mic is None:
                mixed = sysb
            elif sysb is None:
                mixed = mic
            else:
                mixed = np.clip(mic + sysb, -1.0, 1.0)
            self._emit(mixed)
            next_tick += FRAME_DURATION_S
            delay = next_tick - time.perf_counter()
            if delay > 0:
                time.sleep(delay)
            else:
                next_tick = time.perf_counter()

    @staticmethod
    def _pop_latest(q: queue.Queue) -> np.ndarray | None:
        item = None
        while True:
            try:
                item = q.get_nowait()
            except queue.Empty:
                return item

    # ------------------------------------------------------------------ delivery
    def _deliver(self, frame_f32: np.ndarray, source: str) -> None:
        if self.on_frame_source is not None:
            frame = self._apply_gain(frame_f32)
            frame_i16 = (frame * 32767.0).astype(np.int16)
            try:
                self.on_frame_source(frame_i16, source)
            except Exception as exc:  # noqa: BLE001
                log.exception("on_frame_source ha sollevato: %s", exc)
            self._tick_level(frame)
            return
        if self.settings.source == "both":
            q = self._mic_q if source == "mic" else self._sys_q
            try:
                q.put_nowait(frame_f32)
            except queue.Full:
                try:
                    q.get_nowait()
                    q.put_nowait(frame_f32)
                except queue.Empty:
                    pass
            return
        self._emit(frame_f32)

    def _apply_gain(self, frame_f32: np.ndarray) -> np.ndarray:
        gain = 10.0 ** (float(self.settings.gain_db) / 20.0)
        if gain != 1.0:
            frame_f32 = np.clip(frame_f32 * gain, -1.0, 1.0)
        return frame_f32

    def _emit(self, frame_f32: np.ndarray) -> None:
        frame_f32 = self._apply_gain(frame_f32)
        frame_i16 = (frame_f32 * 32767.0).astype(np.int16)
        try:
            self.on_frame(frame_i16)
        except Exception as exc:  # noqa: BLE001
            log.exception("on_frame ha sollevato: %s", exc)
        self._tick_level(frame_f32)

    def _tick_level(self, frame_f32: np.ndarray) -> None:
        self._level_counter += 1
        if self.on_level and self._level_counter % 2 == 0:
            rms = float(np.sqrt(np.mean(np.square(frame_f32))) + 1e-9)
            peak = float(np.max(np.abs(frame_f32)))
            dbfs = 20.0 * np.log10(max(rms, 1e-6))
            self.on_level(float(dbfs), peak)

    def _fail(self, message: str) -> None:
        log.error(message)
        if self.on_error:
            self.on_error(message)
