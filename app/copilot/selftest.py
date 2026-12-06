"""Self-test da terminale.

    python -m copilot.selftest
    python -m copilot.selftest --audio tests/fixtures/it_question.wav --model tiny --skip-pipeline

Verifica dipendenze, dispositivi audio, VAD, trascrizione reale e pipeline completa,
stampando numeri misurati (RTF, latenza) invece di impressioni.
"""

from __future__ import annotations

import argparse
import sys
import time
import wave
from pathlib import Path

import numpy as np

from .asr import AsrEngine
from .audio import list_devices
from .config import MODELS_DIR, Settings
from .llm import demo_suggestion, is_question
from .stream import StreamingPipeline
from .vad import FRAME_SAMPLES, build_vad


def hr(title: str) -> None:
    print("\n" + "-" * 68)
    print(f"  {title}")
    print("-" * 68)


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path), "rb") as wf:
        if wf.getnchannels() != 1 or wf.getsampwidth() != 2:
            raise SystemExit(f"{path}: serve WAV mono 16 bit")
        return np.frombuffer(wf.readframes(wf.getnframes()), dtype=np.int16)


def main(argv: list[str] | None = None) -> int:
    try:  # console Windows: senza questo i caratteri accentati esplodono in cp1252
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = argparse.ArgumentParser(description="Self-test del copilota")
    default_audio = Path(__file__).resolve().parent.parent / "tests" / "fixtures" / "it_question.wav"
    parser.add_argument("--audio", type=Path, default=default_audio)
    parser.add_argument("--model", default="tiny")
    parser.add_argument("--language", default="it", choices=["it", "en"])
    parser.add_argument("--skip-asr", action="store_true")
    parser.add_argument("--skip-pipeline", action="store_true")
    args = parser.parse_args(argv)

    failures: list[str] = []
    settings = Settings()
    settings.model = args.model
    settings.language = args.language
    settings.cpu_threads = 8

    hr("1. Dipendenze")
    for name in ("numpy", "faster_whisper", "ctranslate2", "onnxruntime", "fastapi", "uvicorn", "sounddevice", "soundcard"):
        try:
            mod = __import__(name)
            version = getattr(mod, "__version__", "?")
            print(f"  ✓ {name:16} {version}")
        except Exception as exc:  # noqa: BLE001
            print(f"  ✗ {name:16} {exc}")
            failures.append(f"dipendenza mancante: {name}")

    hr("2. Dispositivi audio")
    devices = list_devices()
    print(f"  ingressi: {len(devices['inputs'])}, loopback: {len(devices['loopbacks'])}")
    for dev in devices["inputs"][:6]:
        mark = "★" if dev["is_default"] else " "
        print(f"  {mark} [{dev['index']:>2}] {dev['name'][:52]} ({dev['hostapi']})")
    for dev in devices["loopbacks"][:4]:
        print(f"    loopback: {dev['name'][:52]}")
    if not devices["inputs"] and not devices["loopbacks"]:
        failures.append("nessun dispositivo audio")

    if not args.skip_asr:
        pcm = read_wav(args.audio)
        hr("3. VAD")
        for backend in ("silero", "energy"):
            vad = build_vad(backend, 0.5, MODELS_DIR)
            hits = total = 0
            for i in range(0, len(pcm) - FRAME_SAMPLES, FRAME_SAMPLES):
                total += 1
                hits += 1 if vad.decide(pcm[i : i + FRAME_SAMPLES])[0] else 0
            ratio = hits / max(1, total)
            print(f"  {vad.name:8} frame con voce: {ratio * 100:5.1f}%")
            if vad.name == "silero" and ratio < 0.4:
                failures.append("Silero VAD non rileva il parlato")

        hr(f"4. Trascrizione ({args.model}, {args.language})")
        asr = AsrEngine(models_dir=MODELS_DIR)
        audio = pcm.astype(np.float32) / 32768.0
        t0 = time.perf_counter()
        result = asr.transcribe(audio, settings, beam_size=1)
        total_time = time.perf_counter() - t0
        print(f"  audio: {result.audio_s:.1f}s")
        print(f"  primo run (include caricamento): {total_time:.1f}s")
        print(f"  decode: {result.elapsed_s:.2f}s  RTF {result.rtf:.2f}  ({1 / max(result.rtf, 1e-6):.1f}× realtime)")
        print(f"  lingua: {result.language}")
        print(f"  testo: {result.text!r}")
        if len(result.text.split()) < 4:
            failures.append("trascrizione troppo corta")

        if not args.skip_pipeline:
            hr("5. Pipeline completa (VAD → parziali → finale)")
            events: list[dict] = []
            finals: list[dict] = []
            pipeline = StreamingPipeline(
                asr, settings, emit=events.append, on_final=finals.append, models_dir=MODELS_DIR
            )
            pipeline.configure(settings)
            pipeline.start()
            try:
                started = time.perf_counter()
                pipeline.feed_wav(args.audio, speed=8.0, realtime=True)
                time.sleep(1.5)
            finally:
                pipeline.stop()
            elapsed = time.perf_counter() - started
            counts: dict[str, int] = {}
            for event in events:
                counts[event["type"]] = counts.get(event["type"], 0) + 1
            print(f"  eventi: {counts}")
            print(f"  tempo simulazione: {elapsed:.1f}s")
            for final in finals:
                print(f"  → [{final['latency_ms']:>4} ms] {final['text']}")
            if not finals:
                failures.append("la pipeline non ha prodotto finali")
            if finals:
                print(f"  latenza media finale: {pipeline.stats['avg_final_ms']:.0f} ms")
                print(f"  RTF medio: {pipeline.stats['avg_rtf']:.2f}")

    hr("6. Trigger e modalità demo")
    sample = "Potete controllare il mio ordine 48213?"
    print(f"  è una domanda? {is_question(sample)}")
    print(demo_suggestion([{"speaker": "Cliente", "text": sample, "t": 3}], "it"))
    if not is_question(sample):
        failures.append("il rilevamento domanda non funziona")

    hr("Esito")
    if failures:
        for failure in failures:
            print(f"  ✗ {failure}")
        return 1
    print("  ✓ tutti i controlli superati")
    return 0


if __name__ == "__main__":
    sys.exit(main())
