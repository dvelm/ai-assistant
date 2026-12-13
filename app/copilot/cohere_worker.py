"""Processo figlio per Cohere Transcribe 2: carica il modello una volta sola.

Protocollo: una riga JSON in ingresso, una riga JSON in uscita.

    {"cmd": "load", "model": "CohereLabs/cohere-transcribe-2.0-nano", "threads": 8, "dtype": "float32"}
    {"cmd": "transcribe", "audio": "<base64 float32>", "language": "it"}
    {"cmd": "quit"}

Serve un interprete con torch e transformers >= 5.27 (vedi scripts/setup_asr_cohere.py):
il resto dell'app resta sul suo ambiente, senza toccare le versioni globali.
"""

from __future__ import annotations

import base64
import json
import sys
import time


def _reply(payload: dict) -> None:
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def main() -> int:
    import numpy as np
    import torch
    from transformers import AutoModelForSpeechSeq2Seq, AutoProcessor

    processor = None
    model = None
    model_id = ""
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError as exc:
            _reply({"ok": False, "error": f"richiesta non JSON: {exc}"})
            continue
        cmd = req.get("cmd")
        if cmd == "quit":
            return 0
        if cmd == "load":
            try:
                target = str(req.get("model") or "CohereLabs/cohere-transcribe-2.0-nano")
                threads = int(req.get("threads") or 8)
                dtype = getattr(torch, str(req.get("dtype") or "float32"))
                torch.set_num_threads(max(1, threads))
                t0 = time.perf_counter()
                processor = AutoProcessor.from_pretrained(target)
                model = AutoModelForSpeechSeq2Seq.from_pretrained(target, dtype=dtype)
                model.eval()
                model_id = target
                _reply({"ok": True, "model": target, "load_s": round(time.perf_counter() - t0, 2)})
            except Exception as exc:  # noqa: BLE001
                _reply({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            continue
        if cmd == "transcribe":
            if model is None or processor is None:
                _reply({"ok": False, "error": "modello non caricato"})
                continue
            try:
                raw = base64.b64decode(req.get("audio") or "")
                audio = np.frombuffer(raw, dtype=np.float32).copy()
                language = str(req.get("language") or "it")
                kwargs = {"language": language}
                inputs = processor.apply_transcription_request(audio, **kwargs)
                t0 = time.perf_counter()
                with torch.inference_mode():
                    outputs = model.generate(**inputs.to(model.device, dtype=model.dtype))
                elapsed = time.perf_counter() - t0
                text = processor.decode(
                    outputs,
                    skip_special_tokens=True,
                    audio_chunk_index=inputs.get("audio_chunk_index"),
                )[0]
                _reply(
                    {
                        "ok": True,
                        "text": (text or "").strip(),
                        "language": language,
                        "elapsed_s": round(elapsed, 3),
                        "audio_s": round(audio.size / 16000.0, 2),
                    }
                )
            except Exception as exc:  # noqa: BLE001
                _reply({"ok": False, "error": f"{type(exc).__name__}: {exc}"})
            continue
        _reply({"ok": False, "error": f"comando sconosciuto: {cmd}"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
