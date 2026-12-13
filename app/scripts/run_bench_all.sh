#!/usr/bin/env bash
# Gira tutti i modelli ASR sulle stesse clip, uno dopo l'altro (CPU, nessuna GPU).
set -u
cd "$(dirname "$0")/.." || exit 1
PY=data/venv-cohere/Scripts/python.exe
CLIPS=data/asr-clips

echo "=== whisper base ==="
python scripts/asr_bench.py whisper --clips "$CLIPS" --out "$CLIPS/whisper_base.json" --model base --threads 8 --beam 2 --repeat 1

echo "=== whisper medium ==="
python scripts/asr_bench.py whisper --clips "$CLIPS" --out "$CLIPS/whisper_medium.json" --model medium --threads 8 --beam 2 --repeat 1

echo "=== whisper large-v3-turbo ==="
python scripts/asr_bench.py whisper --clips "$CLIPS" --out "$CLIPS/whisper_turbo.json" --model large-v3-turbo --threads 8 --beam 2 --repeat 1

echo "=== cohere 2B bfloat16 ==="
"$PY" scripts/asr_bench.py cohere --clips "$CLIPS" --out "$CLIPS/cohere_2b.json" --model CohereLabs/cohere-transcribe-2.0 --dtype bfloat16 --threads 8 --repeat 1

echo "=== done ==="
