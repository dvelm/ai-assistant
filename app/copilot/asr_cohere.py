"""Client del processo Cohere Transcribe 2 (transformers >= 5.27).

Il modello gira in un processo figlio con un interprete che ha la versione giusta
di transformers (``data/venv-cohere`` di default). Così l'app non deve aggiornare
le librerie globali e il modello resta caricato una volta sola.
"""

from __future__ import annotations

import base64
import json
import logging
import os
import subprocess
import sys
import threading
from pathlib import Path

import numpy as np

log = logging.getLogger(__name__)

APP_DIR = Path(__file__).resolve().parent.parent
WORKER = Path(__file__).resolve().parent / "cohere_worker.py"


def find_python(app_dir: Path | None = None) -> str:
    """Interprete con torch + transformers >= 5.27, in ordine di preferenza."""
    env = (os.environ.get("COPILOT_COHERE_PYTHON") or "").strip()
    if env and Path(env).exists():
        return env
    root = Path(app_dir or APP_DIR)
    for rel in (
        "data/venv-cohere/Scripts/python.exe",
        "data/venv-cohere/bin/python",
        ".venv-cohere/Scripts/python.exe",
        ".venv-cohere/bin/python",
    ):
        candidate = root / rel
        if candidate.exists():
            return str(candidate)
    return sys.executable


class CohereBackend:
    """Un processo figlio, un modello caricato, una richiesta per volta."""

    def __init__(self, repo: str, threads: int = 8, dtype: str = "float32", app_dir: Path | None = None) -> None:
        self.repo = repo
        self.threads = max(1, int(threads))
        self.dtype = dtype
        self.python = find_python(app_dir)
        self._proc: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._stderr: list[str] = []
        self.last_error: str | None = None

    # ------------------------------------------------------------------ process
    @property
    def alive(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def _start(self) -> None:
        self._start_reader()
        cmd = [self.python, str(WORKER)]
        log.info("avvio worker Cohere: %s", " ".join(cmd))
        self._proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            bufsize=1,
            cwd=str(WORKER.parent.parent),
        )

    def _start_reader(self) -> None:
        self._stderr = []
        proc = self._proc

        def _drain(stream) -> None:
            try:
                for line in stream:
                    line = line.rstrip()
                    if line:
                        self._stderr.append(line)
                        del self._stderr[:-40]
            except Exception:  # noqa: BLE001
                pass

        if proc is not None and proc.stderr is not None:
            threading.Thread(target=_drain, args=(proc.stderr,), daemon=True).start()

    def _send(self, payload: dict) -> dict:
        if not self.alive:
            self._start()
        assert self._proc is not None and self._proc.stdin and self._proc.stdout
        try:
            self._proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
            self._proc.stdin.flush()
        except (BrokenPipeError, OSError) as exc:
            raise RuntimeError(f"worker Cohere non raggiungibile: {exc}") from exc
        line = self._proc.stdout.readline()
        if not line:
            code = self._proc.poll()
            detail = " | ".join(self._stderr[-4:])
            raise RuntimeError(f"worker Cohere chiuso (codice {code}): {detail or 'nessun dettaglio'}")
        reply = json.loads(line)
        if not reply.get("ok"):
            self.last_error = str(reply.get("error") or "errore sconosciuto")
            raise RuntimeError(self.last_error)
        return reply

    def load(self) -> float:
        with self._lock:
            reply = self._send(
                {"cmd": "load", "model": self.repo, "threads": self.threads, "dtype": self.dtype}
            )
        return float(reply.get("load_s") or 0.0)

    def transcribe(self, audio: np.ndarray, language: str = "it") -> dict:
        audio = np.asarray(audio, dtype=np.float32).reshape(-1)
        payload = {
            "cmd": "transcribe",
            "audio": base64.b64encode(audio.tobytes()).decode("ascii"),
            "language": "auto" if language == "auto" else language,
        }
        with self._lock:
            return self._send(payload)

    def close(self) -> None:
        proc = self._proc
        self._proc = None
        if proc is None:
            return
        try:
            if proc.poll() is None and proc.stdin:
                proc.stdin.write('{"cmd": "quit"}\n')
                proc.stdin.flush()
                proc.wait(timeout=5)
        except Exception:  # noqa: BLE001
            pass
        finally:
            if proc.poll() is None:
                proc.kill()
