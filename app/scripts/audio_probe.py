"""Sonda audio: apre microfono e loopback per N secondi e riporta frame e livelli.

    python scripts/audio_probe.py --seconds 2

Serve a capire in fretta se il problema è il dispositivo, il permesso o l'app.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from copilot.audio import AudioCapture, list_devices  # noqa: E402
from copilot.config import Settings  # noqa: E402


def probe(source: str, seconds: float, device: int | None, loopback: str | None) -> bool:
    settings = Settings()
    settings.source = source
    settings.input_device = device
    settings.system_device = loopback
    frames: list[np.ndarray] = []
    levels: list[float] = []
    errors: list[str] = []
    capture = AudioCapture(
        settings,
        on_frame=frames.append,
        on_level=lambda db, peak: levels.append(db),
        on_error=errors.append,
        on_status=lambda msg: print(f"    {msg}"),
    )
    started = time.perf_counter()
    try:
        capture.start()
        time.sleep(seconds)
    finally:
        capture.stop()
    elapsed = time.perf_counter() - started
    audio_s = sum(f.size for f in frames) / 16000.0
    print(f"  {source:7} frame={len(frames):4} audio={audio_s:5.2f}s in {elapsed:4.2f}s livelli={len(levels)}")
    if errors:
        print(f"  {source:7} ERRORE: {errors[0]}")
        return False
    if frames:
        pcm = np.concatenate(frames).astype(np.float32) / 32768.0
        rms = float(np.sqrt(np.mean(pcm**2)))
        peak = float(np.abs(pcm).max())
        print(f"  {source:7} rms={rms:.5f} peak={peak:.3f}")
        return audio_s >= seconds * 0.6
    return False


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--seconds", type=float, default=2.0)
    parser.add_argument("--source", choices=["mic", "system", "both", "all"], default="all")
    args = parser.parse_args()

    devices = list_devices()
    print(f"ingressi: {len(devices['inputs'])}, loopback: {len(devices['loopbacks'])}")
    ok = True
    if args.source in {"mic", "both", "all"}:
        ok &= probe("mic", args.seconds, None, None)
    if args.source in {"system", "both", "all"} and devices["loopbacks"]:
        ok &= probe("system", args.seconds, None, devices["loopbacks"][0]["id"])
    elif args.source == "system":
        print("nessun loopback disponibile")
        ok = False
    print("esito:", "ok" if ok else "problemi rilevati")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
