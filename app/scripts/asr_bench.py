"""Benchmark ASR locale su CPU: clip da una registrazione reale.

Modalita':
  scan    cerca la registrazione con piu' parlato (Silero VAD)
  clips   estrae clip brevi e puliti da un wav
  whisper bench con faster-whisper (motore attuale)
  cohere  bench con Cohere Transcribe 2 (transformers >= 5.27)

Esempio:
  python scripts/asr_bench.py scan
  python scripts/asr_bench.py clips --wav data/recordings/x.wav --out data/asr-clips
  python scripts/asr_bench.py whisper --clips data/asr-clips --out data/asr-clips/whisper.json
  data/venv-cohere/Scripts/python scripts/asr_bench.py cohere --clips data/asr-clips --out data/asr-clips/cohere.json
"""

from __future__ import annotations

import argparse
import glob
import json
import platform
import sys
import time
import wave
from pathlib import Path

import numpy as np

APP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(APP))

SR = 16000
FRAME = 512  # 32 ms, come la pipeline


def read_wav(path: str | Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        assert w.getframerate() == SR, f"{path}: {w.getframerate()} Hz"
        channels = w.getnchannels()
        data = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        if channels > 1:
            data = data.reshape(-1, channels).mean(axis=1).astype(np.int16)
    return data


def write_wav(path: str | Path, data: np.ndarray) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(np.clip(data, -32768, 32767).astype(np.int16).tobytes())


def build_vad():
    from copilot.vad import build_vad as _build

    return _build("silero", 0.5, APP / "models")


def speech_mask(data: np.ndarray):
    vad = build_vad()
    n = data.shape[0] // FRAME
    probs = np.zeros(n, dtype=np.float32)
    for i in range(n):
        speech, score = vad.decide(data[i * FRAME : (i + 1) * FRAME])
        probs[i] = score if speech else 0.0
    return probs


def cmd_scan(args) -> None:
    rows = []
    for path in sorted(glob.glob(str(APP / "data/recordings/**/*.wav"), recursive=True)):
        try:
            data = read_wav(path)
        except Exception as exc:  # noqa: BLE001
            print("skip", path, exc)
            continue
        if data.size > SR * args.seconds:
            data = data[: SR * args.seconds]
        probs = speech_mask(data)
        speech_s = float((probs > 0).sum() * FRAME) / SR
        rows.append((speech_s, path, round(data.size / SR, 1)))
    rows.sort(reverse=True)
    for speech_s, path, dur in rows[: args.top]:
        print(f"{speech_s:7.1f}s speech / {dur:6.1f}s  {path}")


def cmd_clips(args) -> None:
    data = read_wav(args.wav)
    if data.size > SR * args.seconds:
        data = data[: SR * args.seconds]
    probs = speech_mask(data)
    speaking = probs > 0
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    min_gap = int(0.45 * SR / FRAME)
    min_len = int(1.2 * SR / FRAME)
    max_len = int(args.max_s * SR / FRAME)
    pad = int(0.2 * SR / FRAME)

    idx = 0
    i = 0
    n = len(speaking)
    while i < n:
        if not speaking[i]:
            i += 1
            continue
        start = i
        last = i
        j = i
        while j < n:
            if speaking[j]:
                last = j
            elif j - last >= min_gap:
                break
            j += 1
        end = min(last + 1, n)
        if end - start >= min_len:
            # spezza i blocchi troppo lunghi
            pos = start
            while pos < end:
                chunk_end = min(end, pos + max_len)
                if chunk_end - pos >= min_len:
                    a = max(0, pos - pad) * FRAME
                    b = min(n, chunk_end + pad) * FRAME
                    idx += 1
                    name = out / f"clip_{idx:02d}.wav"
                    write_wav(name, data[a:b])
                    print(f"{name.name}  {round((b - a) / SR, 2)}s")
                pos = chunk_end
        i = max(end, i + 1)
    print("clips:", idx)


def _hotwords() -> str:
    from copilot.config import Settings

    return Settings().hotwords


def cmd_whisper(args) -> None:
    from faster_whisper import WhisperModel

    clips = sorted(glob.glob(str(Path(args.clips) / "*.wav")))
    t0 = time.perf_counter()
    model = WhisperModel(
        args.model,
        device="cpu",
        compute_type=args.compute,
        cpu_threads=args.threads,
        num_workers=1,
        download_root=str(APP / "models"),
    )
    load_s = time.perf_counter() - t0
    rows = []
    # warmup
    model.transcribe(np.zeros(SR, dtype=np.float32), language="it", beam_size=1)
    for path in clips:
        audio = read_wav(path).astype(np.float32) / 32768.0
        times = []
        text = ""
        for _ in range(args.repeat):
            t = time.perf_counter()
            segments, info = model.transcribe(
                audio,
                language="it",
                beam_size=args.beam,
                vad_filter=False,
                condition_on_previous_text=False,
                without_timestamps=True,
                temperature=0.0,
                compression_ratio_threshold=2.4,
                no_speech_threshold=0.6,
                log_prob_threshold=-1.0,
                hotwords=_hotwords() or None,
            )
            text = " ".join(s.text.strip() for s in segments).strip()
            times.append(time.perf_counter() - t)
        dur = audio.size / SR
        rows.append(
            {
                "clip": Path(path).name,
                "audio_s": round(dur, 2),
                "text": text,
                "elapsed_s": [round(x, 3) for x in times],
                "best_s": round(min(times), 3),
                "rtf": round(min(times) / dur, 3),
            }
        )
    payload = {
        "engine": "faster-whisper",
        "model": args.model,
        "compute": args.compute,
        "threads": args.threads,
        "beam": args.beam,
        "cpu": platform.processor(),
        "load_s": round(load_s, 2),
        "rows": rows,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        print(f"{r['clip']} {r['audio_s']:5.1f}s best={r['best_s']:6.3f}s rtf={r['rtf']:5.3f}  {r['text'][:90]}")
    print("load_s", payload["load_s"])


def cmd_cohere(args) -> None:
    import torch
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

    dtype = getattr(torch, args.dtype)
    torch.set_num_threads(args.threads)
    torch.set_num_interop_threads(1)
    clips = sorted(glob.glob(str(Path(args.clips) / "*.wav")))
    t0 = time.perf_counter()
    processor = AutoProcessor.from_pretrained(args.model)
    model = AutoModelForSpeechSeq2Seq.from_pretrained(args.model, dtype=dtype)
    model.eval()
    load_s = time.perf_counter() - t0
    rows = []
    # warmup su 1 s di silenzio
    warm = processor.apply_transcription_request(np.zeros(SR, dtype=np.float32), language="it")
    with torch.inference_mode():
        model.generate(**warm.to(model.device, dtype=model.dtype))
    for path in clips:
        audio = read_wav(path).astype(np.float32) / 32768.0
        times = []
        text = ""
        for _ in range(args.repeat):
            inputs = processor.apply_transcription_request(audio, language="it")
            t = time.perf_counter()
            with torch.inference_mode():
                outputs = model.generate(**inputs.to(model.device, dtype=model.dtype))
            times.append(time.perf_counter() - t)
            text = processor.decode(
                outputs, skip_special_tokens=True, audio_chunk_index=inputs["audio_chunk_index"]
            )[0]
        dur = audio.size / SR
        rows.append(
            {
                "clip": Path(path).name,
                "audio_s": round(dur, 2),
                "text": text,
                "elapsed_s": [round(x, 3) for x in times],
                "best_s": round(min(times), 3),
                "rtf": round(min(times) / dur, 3),
            }
        )
    payload = {
        "engine": "cohere-transformers",
        "model": args.model,
        "dtype": args.dtype,
        "threads": args.threads,
        "cpu": platform.processor(),
        "load_s": round(load_s, 2),
        "rows": rows,
    }
    Path(args.out).write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    for r in rows:
        print(f"{r['clip']} {r['audio_s']:5.1f}s best={r['best_s']:6.3f}s rtf={r['rtf']:5.3f}  {r['text'][:90]}")
    print("load_s", payload["load_s"])


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("scan")
    s.add_argument("--seconds", type=int, default=120)
    s.add_argument("--top", type=int, default=8)
    s.set_defaults(func=cmd_scan)

    c = sub.add_parser("clips")
    c.add_argument("--wav", required=True)
    c.add_argument("--out", required=True)
    c.add_argument("--seconds", type=int, default=180)
    c.add_argument("--max-s", type=float, default=10.0)
    c.set_defaults(func=cmd_clips)

    w = sub.add_parser("whisper")
    w.add_argument("--clips", required=True)
    w.add_argument("--out", required=True)
    w.add_argument("--model", default="small")
    w.add_argument("--compute", default="int8")
    w.add_argument("--threads", type=int, default=8)
    w.add_argument("--beam", type=int, default=2)
    w.add_argument("--repeat", type=int, default=2)
    w.set_defaults(func=cmd_whisper)

    co = sub.add_parser("cohere")
    co.add_argument("--clips", required=True)
    co.add_argument("--out", required=True)
    co.add_argument("--model", default="CohereLabs/cohere-transcribe-2.0-nano")
    co.add_argument("--dtype", default="float32", choices=["float32", "bfloat16"])
    co.add_argument("--threads", type=int, default=8)
    co.add_argument("--repeat", type=int, default=2)
    co.set_defaults(func=cmd_cohere)

    args = ap.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
