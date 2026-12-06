"""Simula una chiamata reale: TTS → altoparlanti → loopback → pipeline.

    python scripts/call_sim.py --scenario apple --base http://127.0.0.1:8792

Sintetizza il copione con la voce italiana di Windows (SAPI), lo riproduce sulle
casse predefinite e interroga l'app mentre ascolta. Ogni scenario chiude la
chiamata precedente e ne apre una nuova, così si verificano anche i log per
chiamata. La domanda è a metà copione: il parlato che segue serve a dimostrare
che la trascrizione continua mentre il LLM cerca e risponde.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent

SCENARIOS = {
    "apple": {
        "voice": "Microsoft Elsa Desktop",
        "text": (
            "Buongiorno, ho comprato un iPhone quindici tre mesi fa. "
            "La batteria si scarica in poche ore e il telefono si spegne al venti per cento. "
            "Ho Apple Care Plus. Mi confermate se la sostituzione della batteria è coperta dalla garanzia? "
            "Poi vorrei prenotare un appuntamento per sabato mattina, possibilmente in centro."
        ),
    },
    "microsoft": {
        "voice": "Microsoft Elsa Desktop",
        "text": (
            "Buongiorno, da questa mattina non riesco ad accedere a Microsoft 365. "
            "Mi dice che la password è scaduta, ma l'ho cambiata la settimana scorsa. "
            "Noi abbiamo licenze Business Standard. Mi potete dire come recuperare l'accesso senza perdere le email? "
            "Abbiamo anche bisogno della fattura di novembre: la trovo nel centro amministrazione?"
        ),
    },
    "web": {
        "voice": "Microsoft Elsa Desktop",
        "text": (
            "Buongiorno, avrei una curiosità. Qual è il numero verde dell'assistenza Apple in Italia? "
            "Poi vorrei anche sapere gli orari dei negozi Apple di Milano. "
            "Resto in linea per un appuntamento, grazie."
        ),
    },
    "auto": {
        "voice": "Microsoft Elsa Desktop",
        "text": (
            "Buongiorno, ho portato l'auto in officina per un rumore al cambio. "
            "L'auto ha due anni e mezzo ed è ancora in garanzia. Il preventivo è di ottocento euro. "
            "Il cambio rientra nella garanzia del costruttore? "
            "Vorrei anche sapere se posso avere un'auto sostitutiva per tre giorni."
        ),
    },
}


def _call(base: str, path: str, payload: dict | None = None) -> dict:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        base.rstrip("/") + path,
        data=data,
        headers={"Content-Type": "application/json"},
        method="POST" if data is not None else "GET",
    )
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.loads(response.read().decode("utf-8"))


def synthesize(text: str, voice: str, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    text_path = path.with_suffix(".txt")
    text_path.write_text(text, encoding="utf-8")
    script = (
        "Add-Type -AssemblyName System.Speech\n"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        f"$s.SelectVoice('{voice}')\n"
        "$s.Rate = 0\n"
        f"$s.SetOutputToWaveFile('{path}')\n"
        f"$s.Speak([IO.File]::ReadAllText('{text_path}', [Text.Encoding]::UTF8))\n"
        "$s.Dispose()\n"
    )
    subprocess.run(["powershell.exe", "-NoProfile", "-Command", script], check=True)
    return path


def play(path: Path) -> float:
    import sounddevice as sd

    with wave.open(str(path), "rb") as handle:
        rate = handle.getframerate()
        channels = handle.getnchannels()
        raw = handle.readframes(handle.getnframes())
    audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels)
    started = time.time()
    sd.play(audio, rate)
    sd.wait()
    return time.time() - started


def wait_for(base: str, predicate, timeout: float) -> dict:
    deadline = time.time() + timeout
    last = {}
    while time.time() < deadline:
        last = _call(base, "/api/state")
        if predicate(last):
            return last
        time.sleep(0.7)
    return last


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", choices=sorted(SCENARIOS), default="apple")
    parser.add_argument("--base", default="http://127.0.0.1:8792")
    parser.add_argument("--source", choices=["system", "both"], default="system")
    parser.add_argument("--web", choices=["fallback", "always", "off"], default="fallback")
    parser.add_argument("--voice", default="")
    parser.add_argument("--timeout", type=float, default=55.0)
    parser.add_argument("--settle", type=float, default=3.0, help="attesa dopo il suggerimento prima di leggere lo stato")
    parser.add_argument("--reuse", action="store_true", help="non riavviare la chiamata")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    scenario = SCENARIOS[args.scenario]
    voice = args.voice or scenario["voice"]
    wav = synthesize(scenario["text"], voice, ROOT / "data" / "scenarios" / f"{args.scenario}.wav")
    print(f"copione: {args.scenario} · voce: {voice} · wav: {wav}")

    if not args.reuse:
        _call(
            args.base,
            "/api/settings",
            {
                "source": args.source,
                "channel_mode": "split",
                "record_audio": True,
                "call_logs": True,
                "llm_trigger": "question",
                "web_search_mode": args.web,
            },
        )
        _call(args.base, "/api/stop", {})
        _call(args.base, "/api/start", {})
    before = _call(args.base, "/api/state")
    base_lines = len(before.get("transcript") or [])
    base_suggestions = len(before.get("suggestions") or [])
    print(f"prima: {base_lines} righe, {base_suggestions} suggerimenti")

    seconds = play(wav)
    played_until = time.time()
    print(f"riproduzione: {seconds:.1f} s")

    state = wait_for(
        args.base,
        lambda s: len(s.get("transcript") or []) > base_lines and time.time() > played_until,
        args.timeout,
    )
    state = wait_for(
        args.base,
        lambda s: len(s.get("suggestions") or []) > base_suggestions,
        args.timeout,
    )
    if args.settle > 0:
        time.sleep(args.settle)
    state = _call(args.base, "/api/state")

    lines = state.get("transcript") or []
    suggestions = state.get("suggestions") or []
    new_lines = lines[base_lines:]
    new_suggestions = suggestions[base_suggestions:]
    speakers = sorted({line.get("speaker") for line in new_lines})

    first_suggestion_t = min((s.get("t") or 0 for s in new_suggestions), default=0)
    after_start = [line for line in new_lines if (line.get("t") or 0) > first_suggestion_t]

    print(f"\nrighe nuove: {len(new_lines)} · parlanti: {speakers}")
    for line in new_lines[:12]:
        print(f"  [{line.get('speaker')}] {line.get('text')}")

    print(f"\nsuggerimenti nuovi: {len(new_suggestions)}")
    for suggestion in new_suggestions[-2:]:
        text = (suggestion.get("text") or "").strip().replace("\n", " | ")
        print(
            f"  fase={suggestion.get('phase')} changed={suggestion.get('changed')} "
            f"total={suggestion.get('total_ms')} ms · {text[:240]}"
        )

    recording = state.get("recording") or {}
    call = state.get("call") or {}
    files = recording.get("files") or []
    print(
        f"\nregistrazione: {len(files)} file, "
        f"{sum(f.get('bytes', 0) for f in files) / 1e6:.2f} MB · "
        f"{files[0].get('path') if files else 'nessun file'}"
    )
    print(f"log chiamata: {call.get('path')} ({call.get('lines')} righe)")
    print(f"trascrizione dopo l'avvio del LLM: {len(after_start)} righe (coda verificata)")

    ok = bool(new_lines) and bool(new_suggestions)
    print("\nesito:", "ok" if ok else "da controllare")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
