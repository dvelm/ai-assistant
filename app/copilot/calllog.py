"""Log di ogni chiamata: un JSONL macchina-leggibile e un Markdown da leggere.

Ogni pressione di «Avvia» apre una nuova chiamata. Il log raccoglie, con
timestamp, l'inizio, ogni turno trascritto (chi parla compreso), i suggerimenti
del LLM con le fonti e la fine con i file audio registrati.

Due file per chiamata, stesso nome:

* ``.jsonl`` — un evento per riga, comodo per analisi e script;
* ``.md`` — la stessa sequenza in forma leggibile, da allegare o stampare.

Le scritture sono immediate (flush a ogni riga): se l'app si chiude male, quello
che è stato detto fino a quel momento resta su disco.
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path

log = logging.getLogger(__name__)


def _clock(t: float | None = None) -> str:
    return datetime.fromtimestamp(t or time.time()).strftime("%H:%M:%S")


class CallLog:
    def __init__(self, folder: str | Path, enabled: bool = True) -> None:
        self.enabled = enabled
        self.folder = Path(folder)
        self.path: Path | None = None
        self.markdown_path: Path | None = None
        self.started_at: float | None = None
        self.lines = 0
        self._lock = threading.Lock()
        self._jsonl = None
        self._md = None

    # ------------------------------------------------------------------ public
    def start(self, meta: dict | None = None) -> None:
        if not self.enabled:
            return
        now = datetime.now()
        out_dir = self.folder / now.strftime("%Y-%m-%d")
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = now.strftime("%H-%M-%S")
        self.path = out_dir / f"{stem}.jsonl"
        self.markdown_path = out_dir / f"{stem}.md"
        self.started_at = time.time()
        self._jsonl = self.path.open("w", encoding="utf-8")
        self._md = self.markdown_path.open("w", encoding="utf-8")
        self._md.write(f"# Chiamata {now.strftime('%d/%m/%Y %H:%M:%S')}\n\n")
        for key, value in (meta or {}).items():
            if value in (None, "", [], {}):
                continue
            self._md.write(f"- **{key}**: {value}\n")
        self._md.write("\n---\n\n")
        self._md.flush()
        self._write({"type": "call_start", "meta": meta or {}})

    def line(self, record: dict) -> None:
        if not self._jsonl or not self._md:
            return
        payload = {
            "type": "line",
            "ts": record.get("t") or time.time(),
            "speaker": record.get("speaker") or "Interlocutore",
            "text": record.get("text") or "",
            "channel": record.get("channel"),
            "duration_s": record.get("duration_s"),
            "latency_ms": record.get("latency_ms"),
        }
        self._write(payload)
        with self._lock:
            if self._md:
                self._md.write(f"[{_clock(payload['ts'])}] **{payload['speaker']}**: {payload['text']}\n\n")
                self._md.flush()

    def suggestion(self, record: dict) -> None:
        if not self._jsonl or not self._md:
            return
        payload = {
            "type": "suggestion",
            "ts": record.get("t") or time.time(),
            "id": record.get("id"),
            "phase": record.get("phase"),
            "text": record.get("text") or "",
            "changed": record.get("changed"),
            "model": record.get("model"),
            "provider": record.get("provider"),
            "sources": [s.get("title") or s.get("url") for s in (record.get("sources") or [])],
            "first_token_ms": record.get("first_token_ms"),
            "total_ms": record.get("total_ms"),
        }
        self._write(payload)
        with self._lock:
            if self._md:
                badge = {"draft": "anteprima", "verified": "verificata"}.get(payload["phase"], "suggerimento")
                if payload.get("changed"):
                    badge = "corretta"
                self._md.write(f"> **{badge.title()}** ({_clock(payload['ts'])})\n>\n")
                for row in payload["text"].splitlines():
                    self._md.write(f"> {row}\n")
                if payload["sources"]:
                    self._md.write(">\n> Fonti: " + ", ".join(str(s) for s in payload["sources"] if s) + "\n")
                self._md.write("\n")
                self._md.flush()

    def close(self, meta: dict | None = None) -> None:
        if not self._jsonl:
            return
        self._write({"type": "call_end", "meta": meta or {}, "lines": self.lines})
        with self._lock:
            if self._md:
                self._md.write("---\n\n**Fine chiamata** " + _clock() + "\n")
                self._md.flush()
        for handle in (self._jsonl, self._md):
            try:
                handle.close()
            except Exception:  # noqa: BLE001
                pass
        self._jsonl = None
        self._md = None

    def status(self) -> dict:
        return {
            "enabled": self.enabled,
            "path": str(self.path) if self.path else None,
            "markdown": str(self.markdown_path) if self.markdown_path else None,
            "lines": self.lines,
            "running": self._jsonl is not None,
        }

    # ------------------------------------------------------------------ internal
    def _write(self, payload: dict) -> None:
        payload.setdefault("ts", time.time())
        payload["clock"] = _clock(payload["ts"])
        line = json.dumps(payload, ensure_ascii=False) + "\n"
        with self._lock:
            if not self._jsonl:
                return
            try:
                self._jsonl.write(line)
                self._jsonl.flush()
                if payload.get("type") == "line":
                    self.lines += 1
            except Exception as exc:  # noqa: BLE001
                log.warning("scrittura log chiamata fallita: %s", exc)
