"""Test end-to-end dell'audio: scansione ingressi + loopback con playback reale.

    python scripts/audio_e2e.py

1. apre ogni ingresso per ~0,8 s e riporta il picco (per capire se il microfono è muto);
2. riproduce un WAV di prova sull'uscita predefinita e lo registra dal loopback WASAPI;
3. trascrive ciò che ha registrato con faster-whisper.

Serve a distinguere un problema di dispositivo/permessi da un problema dell'app.
"""

from __future__ import annotations

import sys
import time
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from copilot.asr import AsrEngine  # noqa: E402
from copilot.audio import AudioCapture, list_devices  # noqa: E402
from copilot.config import MODELS_DIR, Settings  # noqa: E402

FIXTURE = ROOT / "tests" / "fixtures" / "it_question.wav"


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)


def scan_inputs(seconds: float = 0.8) -> None:
    import sounddevice as sd

    print("— scansione ingressi —")
    for dev in list_devices()["inputs"]:
        if "Mapper" in dev["name"] or "primario" in dev["name"]:
            continue
        settings = Settings()
        settings.source = "mic"
        settings.input_device = dev["index"]
        peaks: list[float] = []
        frames: list[np.ndarray] = []
        errors: list[str] = []
        cap = AudioCapture(settings, on_frame=frames.append, on_error=errors.append)
        try:
            cap.start()
            time.sleep(seconds)
        finally:
            cap.stop()
        peak = 0.0
        if frames:
            pcm = np.concatenate(frames).astype(np.float32) / 32768.0
            peak = float(np.abs(pcm).max())
        state = f"picco {peak:.4f}" if frames else f"errore {errors[:1]}"
        print(f"  [{dev['index']:>2}] {dev['name'][:46]:46} {state}")


def loopback_playback(seconds: float = 10.5) -> np.ndarray | None:
    import sounddevice as sd

    devices = list_devices()
    if not devices["loopbacks"]:
        print("nessun loopback disponibile")
        return None
    settings = Settings()
    settings.source = "system"
    settings.system_device = devices["loopbacks"][0]["id"]
    frames: list[np.ndarray] = []
    errors: list[str] = []
    cap = AudioCapture(settings, on_frame=frames.append, on_error=errors.append, on_status=lambda m: print("  ", m))
    pcm = read_wav(FIXTURE)
    cap.start()
    try:
        sd.play(pcm, samplerate=16000, blocking=False)
        time.sleep(seconds)
    finally:
        sd.stop()
        cap.stop()
    if errors:
        print("errore loopback:", errors[0])
        return None
    if not frames:
        return None
    return np.concatenate(frames)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    scan_inputs()
    print("\n— loopback con playback reale —")
    recorded = loopback_playback()
    if recorded is None or recorded.size == 0:
        print("registrazione vuota")
        return 1
    audio = recorded.astype(np.float32) / 32768.0
    print(f"registrati {audio.size / 16000:.1f}s, rms={np.sqrt((audio**2).mean()):.4f}, peak={np.abs(audio).max():.3f}")
    if np.abs(audio).max() < 0.001:
        print("segnale assente: volume di sistema a zero o uscita muta")
        return 1
    settings = Settings()
    settings.model = "tiny"
    settings.language = "it"
    engine = AsrEngine(models_dir=MODELS_DIR)
    result = engine.transcribe(audio, settings, beam_size=1)
    print(f"trascrizione loopback ({result.elapsed_s:.2f}s, RTF {result.rtf:.2f}):")
    print("  ", result.text)
    return 0 if len(result.text.split()) >= 4 else 1


if __name__ == "__main__":
    raise SystemExit(main())
