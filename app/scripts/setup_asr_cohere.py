"""Prepara l'interprete per Cohere Transcribe 2 (transformers >= 5.27).

    python scripts/setup_asr_cohere.py

Crea ``data/venv-cohere`` con le librerie di sistema (torch è già installato) e
installa solo transformers e le sue dipendenze. L'app usa questo interprete per
il modello Cohere; l'ambiente Python principale resta com'è.
"""

from __future__ import annotations

import subprocess
import sys
import venv
from pathlib import Path

APP = Path(__file__).resolve().parent.parent
VENV = APP / "data" / "venv-cohere"


def main() -> int:
    if not VENV.exists():
        print(f"creo {VENV} (con le librerie di sistema)")
        venv.EnvBuilder(with_pip=True, system_site_packages=True, clear=False).create(VENV)
    python = VENV / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
    if not python.exists():
        print(f"interprete non trovato: {python}")
        return 1
    cmd = [str(python), "-m", "pip", "install", "--upgrade", "--disable-pip-version-check", "transformers>=5.27"]
    print(" ".join(cmd))
    result = subprocess.run(cmd)
    if result.returncode != 0:
        return result.returncode
    check = [str(python), "-c", "import torch, transformers; print('torch', torch.__version__, '| transformers', transformers.__version__)"]
    return subprocess.run(check).returncode


if __name__ == "__main__":
    raise SystemExit(main())
