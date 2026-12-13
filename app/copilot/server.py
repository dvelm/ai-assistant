"""Server locale: REST + WebSocket + UI statica.

Un solo processo. Gli eventi nascono su thread (audio, decode) e vengono rimandati
al loop asyncio con ``call_soon_threadsafe``: nessuna scrittura WebSocket da un thread.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
import time
import uuid
from collections import deque
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import __version__
from .asr import AsrEngine
from .audio import AudioCapture, list_devices
from .calllog import CallLog
from . import asr_models
from .config import (
    APP_DIR,
    DATA_DIR,
    DEFAULT_MODEL,
    DOCS_DIR,
    MODELS_DIR,
    Settings,
    clear_api_key,
    coerce_settings,
    load_settings,
    save_settings,
)
from .deepfetch import DeepFetch
from .knowledge import KnowledgeBase
from .llm import (
    LlmClient,
    LlmError,
    build_compaction_messages,
    build_messages,
    context_budget,
    demo_suggestion,
    is_context_error,
    is_question,
    mechanical_compact,
    messages_tokens,
)
from .recorder import ContinuousRecorder
from .providers import (
    default_registry,
    load_keys,
    load_registry,
    resolve,
    save_key,
    save_registry,
)
from .stream import StreamingPipeline
from .websearch import WebSearch

log = logging.getLogger(__name__)

WEB_DIR = APP_DIR / "web"
FIXTURES = APP_DIR / "tests" / "fixtures"
# sotto questo punteggio BM25 il documento non basta e si prova il web (modo fallback)
WEB_FALLBACK_SCORE = 1.8
_TOKEN_RE = re.compile(r"[a-z0-9àèéìòùâêîôû]+")


_VERDICT_RE = re.compile(r"^\s*VERDETTO\s*:\s*(CONFERMA|CORREZIONE)\b[ \t]*", re.I | re.M)


def _split_verdict(text: str) -> tuple[str, str]:
    """Estrae la prima riga 'VERDETTO: ...' e restituisce (verdetto, testo pulito)."""
    match = _VERDICT_RE.search(text or "")
    if not match:
        return "", text or ""
    cleaned = ((text or "")[: match.start()] + (text or "")[match.end() :]).strip()
    return match.group(1).lower(), cleaned


def _material_change(draft: str, verified: str) -> bool:
    """Vero se la verifica ha cambiato la sostanza della risposta."""
    a = " ".join(_TOKEN_RE.findall((draft or "").lower()))
    b = " ".join(_TOKEN_RE.findall((verified or "").lower()))
    if not a or not b:
        return True
    if ("non so" in a) != ("non so" in b):
        return True
    ta, tb = set(a.split()), set(b.split())
    return len(ta & tb) / max(1, len(ta | tb)) < 0.62

_IT = {
    "app": "Copilota Live",
    "tagline": "assistente in tempo reale per il call center",
}
_EN = {"app": "Live Copilot", "tagline": "real-time assistant for your call center"}


class Hub:
    """Fan-out degli eventi alle finestre aperte, con coda per connessione."""

    def __init__(self) -> None:
        self._clients: dict[WebSocket, asyncio.Queue] = {}
        self._lock = asyncio.Lock()

    async def register(self, ws: WebSocket) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=256)
        async with self._lock:
            self._clients[ws] = q
        return q

    async def unregister(self, ws: WebSocket) -> None:
        async with self._lock:
            self._clients.pop(ws, None)

    async def broadcast(self, event: dict[str, Any]) -> None:
        async with self._lock:
            clients = list(self._clients.items())
        for _ws, q in clients:
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except (asyncio.QueueEmpty, asyncio.QueueFull):
                    pass

    @property
    def count(self) -> int:
        return len(self._clients)


class AppState:
    def __init__(self) -> None:
        self.settings = load_settings()
        self.asr = AsrEngine(models_dir=MODELS_DIR)
        self.llm = LlmClient()
        self.kb = KnowledgeBase(self.settings.docs_path)
        self.web = WebSearch(self.settings.tavily_key, self.settings.brave_key)
        self.deep = DeepFetch()
        self.hub = Hub()
        self.loop: asyncio.AbstractEventLoop | None = None
        self.pipeline: StreamingPipeline | None = None
        self.pipelines: list[StreamingPipeline] = []
        self.pipeline_by_source: dict[str, StreamingPipeline] = {}
        self.capture: AudioCapture | None = None
        self.recorder: ContinuousRecorder | None = None
        self.call_log: CallLog | None = None
        self._line_counter = 0
        self._suggestion_running = False
        self._pending_suggestion: dict | None = None
        # contesto compattato: riassunto dei turni vecchi e indice coperto
        self.context_summary = ""
        self.context_upto = 0
        self.context_compactions = 0
        self.running = False
        self.capture_error: str | None = None
        self.status_message = "pronto"
        # la chiamata intera resta in memoria: il contesto LLM la usa dall'inizio
        self.transcript: deque[dict] = deque(maxlen=4000)
        # nessun limite: le risposte già date devono restare accessibili
        self.suggestions: list[dict] = []
        self.suggestion_task: asyncio.Task | None = None
        self.suggestion_id: str | None = None
        self._debounce: asyncio.TimerHandle | None = None
        self._warm_thread: threading.Thread | None = None
        self._sim_thread: threading.Thread | None = None
        self._download_thread: threading.Thread | None = None
        self.started_at: float | None = None

    # ------------------------------------------------------------------ emit
    def emit_threadsafe(self, event: dict) -> None:
        if self.loop and self.loop.is_running():
            self.loop.call_soon_threadsafe(asyncio.create_task, self.hub.broadcast(event))

    def emit(self, event: dict) -> None:
        if self.loop and self.loop.is_running():
            asyncio.create_task(self.hub.broadcast(event))

    def set_status(self, message: str, **extra) -> None:
        self.status_message = message
        self.emit_threadsafe({"type": "status", "message": message, "running": self.running, **extra})

    # ------------------------------------------------------------------ asr
    def warmup_async(self) -> None:
        if self._warm_thread and self._warm_thread.is_alive():
            return
        settings = self.settings

        def _run() -> None:
            try:
                self.asr.ensure_loaded(settings, progress=lambda m: self.set_status(m, asr="loading"))
                self.asr.warmup(settings)
                self.set_status("motore pronto", asr="ready")
            except Exception as exc:  # noqa: BLE001
                self.set_status(f"modello non caricato: {exc}", asr="error")
                self.emit_threadsafe({"type": "error", "scope": "asr", "message": str(exc)})

        self._warm_thread = threading.Thread(target=_run, name="asr-warmup", daemon=True)
        self._warm_thread.start()

    # ------------------------------------------------------------------ capture
    def start(self) -> dict:
        if self.running:
            return {"ok": True, "message": "già attivo"}
        self.capture_error = None
        # In "entrambi" i canali restano separati: una pipeline per direzione,
        # così microfono = operatore e loopback = cliente senza diarizzazione.
        split = self.settings.source == "both" and self.settings.channel_mode == "split"
        self.pipelines = []
        self.pipeline_by_source = {}
        if split:
            for source in ("mic", "system"):
                pipeline = StreamingPipeline(
                    self.asr,
                    self.settings,
                    emit=self.emit_threadsafe,
                    on_final=self.on_final,
                    models_dir=MODELS_DIR,
                    emit_stats=False,
                )
                pipeline.source_label = source
                pipeline.configure(self.settings)
                pipeline.start()
                self.pipelines.append(pipeline)
                self.pipeline_by_source[source] = pipeline
            self.pipeline = self.pipelines[0]
        else:
            self.pipeline = StreamingPipeline(
                self.asr,
                self.settings,
                emit=self.emit_threadsafe,
                on_final=self.on_final,
                models_dir=MODELS_DIR,
            )
            self.pipeline.source_label = self.settings.source
            self.pipeline.configure(self.settings)
            self.pipeline.start()
            self.pipelines = [self.pipeline]

        # ogni «Avvia» è una chiamata nuova: la trascrizione precedente non
        # deve finire nel contesto del LLM né nel log della chiamata.
        self.transcript.clear()
        self.suggestions.clear()
        self._line_counter = 0
        self._reset_context()
        self.emit({"type": "cleared"})

        # registrazione continua: parte prima della cattura, così il primo
        # frame utile non resta fuori dal file.
        self.recorder = None
        if self.settings.record_audio:
            try:
                self.recorder = ContinuousRecorder(
                    self.settings.recordings_path, self.settings.record_segment_minutes
                )
                self.recorder.start()
            except Exception as exc:  # noqa: BLE001
                log.exception("registrazione non avviata")
                self.recorder = None
                self.emit_threadsafe({"type": "error", "scope": "record", "message": str(exc)})

        self.call_log = None
        if self.settings.call_logs:
            try:
                self.call_log = CallLog(self.settings.calls_path)
                self.call_log.start(
                    {
                        "sorgente": self.settings.source,
                        "canali": self.settings.channel_mode if self.settings.source == "both" else self.settings.source,
                        "modello": self.settings.llm_model,
                        "trascrizione": self.settings.model,
                        "registrazione": (self.recorder.status().get("folder") if self.recorder else "disattivata"),
                    }
                )
            except Exception as exc:  # noqa: BLE001
                log.exception("log chiamata non avviato")
                self.call_log = None
                self.emit_threadsafe({"type": "error", "scope": "calllog", "message": str(exc)})

        def feed(frame) -> None:
            if self.recorder is not None:
                source = "mic" if self.settings.source == "mic" else "system" if self.settings.source == "system" else "both"
                name = "operatore" if source == "mic" else "cliente" if source == "system" else "mix"
                self.recorder.write(name, frame)
            if self.pipeline is not None:
                self.pipeline.feed_frame(frame)

        def feed_source(frame, source: str) -> None:
            if self.recorder is not None:
                self.recorder.write("operatore" if source == "mic" else "cliente", frame)
            pipeline = self.pipeline_by_source.get(source)
            if pipeline is not None:
                pipeline.feed_frame(frame)

        self.capture = AudioCapture(
            self.settings,
            on_frame=feed,
            on_frame_source=feed_source if split else None,
            on_level=lambda db, peak: self.emit_threadsafe({"type": "level", "db": round(db, 1), "peak": round(peak, 3)}),
            on_error=self.on_capture_error,
            on_status=lambda m: self.set_status(m),
        )
        try:
            self.capture.start()
        except Exception as exc:  # noqa: BLE001
            for pipeline in self.pipelines:
                pipeline.stop()
            self.pipelines = []
            self.pipeline_by_source = {}
            self.pipeline = None
            if self.call_log:
                self.call_log.close({"errore": str(exc)})
                self.call_log = None
            if self.recorder:
                self.recorder.close()
                self.recorder = None
            self.running = False
            self.capture_error = str(exc)
            raise
        self.running = True
        self.started_at = time.time()
        self.warmup_async()
        self.emit({"type": "state", "running": True, "source": self.settings.source})
        self.set_status("in ascolto", capture="on", recording=bool(self.recorder))
        return {"ok": True, "sources": self.capture.active_sources}

    def stop(self) -> dict:
        self.running = False
        if self.capture:
            self.capture.stop()
            self.capture = None
        for pipeline in self.pipelines:
            try:
                pipeline.stop()
            except Exception:  # noqa: BLE001
                log.exception("stop pipeline fallito")
        self.pipelines = []
        self.pipeline_by_source = {}
        self.pipeline = None
        recording = self.recorder.status() if self.recorder else None
        if self.call_log:
            try:
                self.call_log.close(
                    {
                        "fine": time.strftime("%Y-%m-%d %H:%M:%S"),
                        "registrazione": (recording or {}).get("folder"),
                        "file_audio": [f.get("path") for f in (recording or {}).get("files", [])],
                    }
                )
            except Exception:  # noqa: BLE001
                log.exception("chiusura log chiamata fallita")
            self.call_log = None
        if self.recorder:
            try:
                self.recorder.close()
            except Exception:  # noqa: BLE001
                log.exception("chiusura registrazione fallita")
            self.recorder = None
        self.emit({"type": "state", "running": False})
        self.set_status("in pausa", capture="off")
        return {"ok": True}

    def _combined_stats(self) -> dict:
        if not self.pipelines:
            return {}
        if len(self.pipelines) == 1:
            return dict(self.pipelines[0].stats)
        segments = sum(p.stats["segments"] for p in self.pipelines)
        words = sum(p.stats["words"] for p in self.pipelines)
        if not segments:
            return {"segments": 0, "words": words, "avg_final_ms": 0.0, "avg_rtf": 0.0, "last_partial_ms": 0.0}
        avg_final = sum(p.stats["avg_final_ms"] * p.stats["segments"] for p in self.pipelines) / segments
        avg_rtf = sum(p.stats["avg_rtf"] * p.stats["segments"] for p in self.pipelines) / segments
        return {
            "segments": segments,
            "words": words,
            "avg_final_ms": round(avg_final, 1),
            "avg_rtf": round(avg_rtf, 3),
            "last_partial_ms": max(p.stats["last_partial_ms"] for p in self.pipelines),
        }

    def _reset_context(self) -> None:
        self.context_summary = ""
        self.context_upto = 0
        self.context_compactions = 0

    def _context_meta(self, lines: list[dict]) -> dict:
        return {
            "lines": len(lines),
            "compacted": bool(self.context_summary),
            "summary_chars": len(self.context_summary),
            "covered_lines": self.context_upto,
            "compactions": self.context_compactions,
        }

    def _log_suggestion(self, suggestion: dict) -> None:
        if self.call_log:
            try:
                self.call_log.suggestion(suggestion)
            except Exception:  # noqa: BLE001
                log.exception("log del suggerimento fallito")

    def on_capture_error(self, message: str) -> None:
        self.capture_error = message
        self.emit_threadsafe({"type": "error", "scope": "audio", "message": message})
        try:
            self.stop()
        except Exception:
            pass
        self.set_status("errore audio", capture="error")

    # ------------------------------------------------------------------ finals
    def on_final(self, event: dict) -> None:
        self._line_counter += 1
        line = {
            "id": f"l{self._line_counter}",
            "channel": event.get("channel"),
            "seg": event["seg"],
            "speaker": event.get("speaker", "Operatore"),
            "text": event["text"],
            "t": event["t"],
            "duration_s": event.get("duration_s", 0),
            "latency_ms": event.get("latency_ms", 0),
            "rtf": event.get("rtf", 0),
            "language": event.get("language", self.settings.language),
        }
        self.transcript.append(line)
        self.emit_threadsafe({"type": "line", "line": line})
        self.emit_threadsafe({"type": "stats", **self._combined_stats()})
        if self.call_log:
            try:
                self.call_log.line(line)
            except Exception:  # noqa: BLE001
                log.exception("log della riga fallito")

        trigger = self.settings.llm_trigger
        if trigger == "manual":
            return
        if trigger == "question" and not is_question(line["text"], self.settings.language):
            return
        self.schedule_suggestion(reason="question" if trigger == "question" else "turn")

    def schedule_suggestion(self, reason: str, question: str | None = None) -> None:
        if not self.loop:
            return
        delay = max(0, self.settings.llm_debounce_ms) / 1000.0

        def _fire() -> None:
            asyncio.create_task(self.run_suggestion(reason=reason, question=question))

        if self._debounce:
            self._debounce.cancel()
        self._debounce = self.loop.call_later(delay, _fire)

    # ------------------------------------------------------------------ LLM
    def llm_target(self):
        """Provider, modello e chiave attivi secondo il registro."""
        registry = load_registry()
        return resolve(registry, load_keys())

    def llm_ready(self, provider, key: str) -> bool:
        if provider is None:
            return False
        if not provider.needs_key:
            return True
        return bool(key or self.settings.api_key)

    async def _stream_answer(
        self,
        sid: str,
        messages: list[dict],
        provider,
        model,
        key: str,
        started: float,
    ) -> tuple[str, int | None, str | None]:
        parts: list[str] = []
        first_ms: int | None = None
        error: str | None = None
        try:
            async for token in self.llm.stream(
                self.settings, messages, provider=provider, model=model, api_key=key
            ):
                if first_ms is None:
                    first_ms = int((time.perf_counter() - started) * 1000)
                parts.append(token)
                await self.hub.broadcast({"type": "suggestion_delta", "id": sid, "text": token})
        except asyncio.CancelledError:
            raise
        except LlmError as exc:
            error = str(exc)
        except Exception as exc:  # noqa: BLE001
            log.exception("suggerimento fallito")
            error = str(exc)
        return "".join(parts).strip(), first_ms, error

    async def _demo_answer(self, sid: str, lines: list[dict], started: float) -> tuple[str, int | None]:
        first_ms: int | None = None
        parts: list[str] = []
        text = demo_suggestion(lines, self.settings.language)
        for word in text.split(" "):
            if first_ms is None:
                first_ms = int((time.perf_counter() - started) * 1000)
            parts.append(word + " ")
            await self.hub.broadcast({"type": "suggestion_delta", "id": sid, "text": word + " "})
            await asyncio.sleep(0.012)
        return "".join(parts).strip(), first_ms

    def _prompt(
        self,
        lines: list[dict],
        question: str | None,
        docs: list,
        web: list,
        answers: list[dict],
        **extra,
    ) -> list[dict]:
        return build_messages(
            self.settings,
            lines,
            question,
            docs=docs,
            web=web,
            summary=self.context_summary or None,
            answers=answers,
            context_from=self.context_upto,
            **extra,
        )

    async def _collect_answer(self, messages: list[dict], provider, model, key: str) -> str:
        """Legge la risposta senza inviarla alla UI: serve alla compattazione."""
        parts: list[str] = []
        async for token in self.llm.stream(
            self.settings, messages, provider=provider, model=model, api_key=key
        ):
            parts.append(token)
        return "".join(parts).strip()

    async def _compact_context(
        self,
        lines: list[dict],
        answers: list[dict],
        provider,
        model,
        key: str,
        force: bool = False,
        keep: int | None = None,
    ) -> bool:
        """Fonde i turni vecchi in un riassunto, tenendo gli ultimi in chiaro.

        ``force`` serve dopo un errore di finestra del fornitore: tiene solo
        gli ultimi due turni e compatta tutto il resto. ``keep`` permette di
        ripetere la compattazione in modo più aggressivo nella stessa richiesta.
        """
        if keep is None:
            keep = 2 if force else max(4, int(self.settings.llm_context_lines))
        keep = max(1, int(keep))
        cut = max(1, len(lines) - keep)
        if cut <= self.context_upto:
            return False
        pending = list(lines[self.context_upto:cut])
        summary = ""
        if provider is not None and model is not None:
            try:
                messages = build_compaction_messages(
                    self.settings, self.context_summary, pending, answers
                )
                summary = await self._collect_answer(messages, provider, model, key)
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                log.warning("compattazione del contesto fallita: %s", exc)
        if not summary:
            # senza LLM resta un riassunto meccanico: meglio dei turni persi
            summary = mechanical_compact(self.context_summary, pending, answers)
        if not summary:
            return False
        self.context_summary = summary
        self.context_upto = cut
        self.context_compactions += 1
        log.info(
            "contesto compattato: %s turni nel riassunto, %s caratteri",
            self.context_upto,
            len(self.context_summary),
        )
        return True

    async def run_suggestion(self, reason: str = "manual", question: str | None = None) -> None:
        """Serializza le richieste al LLM.

        Mentre una ricerca/risposta è in corso la trascrizione continua e i nuovi
        turni finiscono in coda: la richiesta successiva parte appena la corrente
        finisce, con il contesto aggiornato. Non si cancella più la verifica a metà.
        """
        if self._suggestion_running:
            self._pending_suggestion = {"reason": reason, "question": question}
            return
        self._suggestion_running = True
        current_reason, current_question = reason, question
        try:
            while True:
                await self._run_suggestion_once(current_reason, current_question)
                pending = self._pending_suggestion
                self._pending_suggestion = None
                if not pending:
                    break
                current_reason = str(pending.get("reason") or "manual")
                current_question = pending.get("question")
        finally:
            self._suggestion_running = False

    async def _run_suggestion_once(self, reason: str, question: str | None) -> None:
        lines = list(self.transcript)
        if not lines and not question:
            return

        sid = uuid.uuid4().hex[:10]
        self.suggestion_id = sid
        started = time.perf_counter()
        docs: list = []
        web_results: list = []
        retrieval = {"docs": 0, "web": "", "web_ms": 0, "errors": []}

        query = self._retrieval_query(lines, question)
        try:
            if self.settings.docs_enabled and query:
                docs = self.kb.search(query, k=self.settings.docs_top_k)
                retrieval["docs"] = len(docs)
            # se la documentazione locale non copre la domanda, il web si interroga sempre
            if self._should_use_web(docs, query):
                outcome = await self.web.search(query[:350], self.settings.web_search_max_results)
                web_results = outcome.results
                retrieval["web"] = outcome.provider
                retrieval["web_ms"] = outcome.elapsed_ms
                retrieval["errors"] = outcome.errors[-2:]
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.exception("retrieval fallito")
            retrieval["errors"] = [str(exc)]

        provider, model, key = self.llm_target()
        ready = self.llm_ready(provider, key) and model is not None
        may_verify = bool(
            ready and web_results and self.settings.deep_fetch_enabled and self.settings.web_fast_answer
        )
        phase = "draft" if may_verify else "single"

        doc_sources = self._dedupe_sources([d.to_source() for d in docs[:6]])[:3]
        web_sources = self._dedupe_sources([r.to_source() for r in web_results[:5]])[:3]
        sources = doc_sources + web_sources

        await self.hub.broadcast(
            {
                "type": "suggestion_start",
                "id": sid,
                "reason": reason,
                "question": question,
                "phase": phase,
            }
        )
        await self.hub.broadcast(
            {
                "type": "suggestion_context",
                "id": sid,
                "docs": doc_sources,
                "web": web_sources,
                "provider": retrieval["web"],
                "ms": retrieval["web_ms"],
            }
        )

        answers = list(self.suggestions)
        demo = False
        if ready:
            budget = context_budget(self.settings, model)
            messages = self._prompt(lines, question, docs, web_results, answers)
            # l'intera conversazione supera la finestra: compatta i turni vecchi
            compacted_once = bool(self.context_summary)
            while messages_tokens(messages) > budget and len(lines) > 4:
                keep = 2 if compacted_once else None
                if not await self._compact_context(
                    lines, answers, provider, model, key, keep=keep
                ):
                    break
                compacted_once = True
                messages = self._prompt(lines, question, docs, web_results, answers)
            text, first_ms, error = await self._stream_answer(
                sid, messages, provider, model, key, started
            )
            if error and is_context_error(error):
                # la stima era bassa: il fornitore ha rifiutato il prompt
                if await self._compact_context(lines, answers, provider, model, key, force=True):
                    messages = self._prompt(lines, question, docs, web_results, answers)
                    text, first_ms, error = await self._stream_answer(
                        sid, messages, provider, model, key, time.perf_counter()
                    )
        else:
            demo = True
            text, first_ms = await self._demo_answer(sid, lines, started)
            error = None

        total_ms = int((time.perf_counter() - started) * 1000)
        suggestion = {
            "id": sid,
            "text": text,
            "reason": reason,
            "question": question,
            "t": time.time(),
            "first_token_ms": first_ms,
            "total_ms": total_ms,
            "demo": demo,
            "error": error,
            "phase": phase,
            "verification_pending": may_verify and not error,
            "model": "demo" if demo else (model.id if model else self.settings.llm_model),
            "model_label": "demo" if demo else (model.label if model else self.settings.llm_model),
            "provider": "demo" if demo else (provider.label if provider else ""),
            "sources": sources,
            "retrieval": retrieval,
            "context": self._context_meta(lines),
        }
        if text or error:
            self.suggestions.append(suggestion)
            self._log_suggestion(suggestion)
        await self.hub.broadcast({"type": "suggestion_done", "suggestion": suggestion})
        if error:
            await self.hub.broadcast({"type": "error", "scope": "llm", "message": error})
            return
        if not (may_verify and text):
            return

        await self._verify_answer(
            draft_id=sid,
            draft_text=text,
            docs=docs,
            web_results=web_results,
            lines=lines,
            question=question,
            reason=reason,
            provider=provider,
            model=model,
            key=key,
            started=started,
            retrieval=retrieval,
        )

    async def _verify_answer(
        self,
        draft_id: str,
        draft_text: str,
        docs: list,
        web_results: list,
        lines: list[dict],
        question: str | None,
        reason: str,
        provider,
        model,
        key: str,
        started: float,
        retrieval: dict,
    ) -> None:
        """Scarica le pagine citate e produce la risposta confermata o corretta."""
        urls = [r.url for r in web_results if r.url]
        await self.hub.broadcast(
            {"type": "suggestion_check", "id": draft_id, "status": "running", "urls": len(urls)}
        )
        try:
            outcome = await self.deep.fetch(urls, limit=self.settings.deep_fetch_pages)
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            log.exception("verifica fallita")
            await self.hub.broadcast(
                {"type": "suggestion_check", "id": draft_id, "status": "error", "error": str(exc)}
            )
            return

        pages = outcome.usable
        errors = [f"{p.url.split('/')[2] if '://' in p.url else p.url}: {p.error}" for p in outcome.pages if p.error]
        if not pages:
            await self.hub.broadcast(
                {
                    "type": "suggestion_check",
                    "id": draft_id,
                    "status": "empty",
                    "ms": outcome.elapsed_ms,
                    "errors": errors[:3],
                }
            )
            return

        await self.hub.broadcast(
            {
                "type": "suggestion_check",
                "id": draft_id,
                "status": "ready",
                "pages": len(pages),
                "ms": outcome.elapsed_ms,
                "errors": errors[:3],
            }
        )

        sid = uuid.uuid4().hex[:10]
        await self.hub.broadcast(
            {
                "type": "suggestion_start",
                "id": sid,
                "reason": reason,
                "question": question,
                "phase": "verified",
                "revises": draft_id,
            }
        )
        answers = [s for s in self.suggestions if s.get("id") != draft_id]
        budget = context_budget(self.settings, model)
        pages_for_prompt = pages
        messages = self._prompt(
            lines, question, docs, web_results, answers, verified=pages_for_prompt, draft=draft_text
        )
        # la verifica aggiunge il testo delle pagine: se sfonda la finestra,
        # prima compatta i turni vecchi, poi accorcia le pagine
        compacted_once = bool(self.context_summary)
        while messages_tokens(messages) > budget and len(lines) > 4:
            keep = 2 if compacted_once else None
            if not await self._compact_context(
                lines, answers, provider, model, key, keep=keep
            ):
                break
            compacted_once = True
            messages = self._prompt(
                lines, question, docs, web_results, answers, verified=pages_for_prompt, draft=draft_text
            )
        if messages_tokens(messages) > budget:
            pages_for_prompt = [
                {
                    "title": getattr(p, "title", "") or "pagina",
                    "url": getattr(p, "url", ""),
                    "text": (getattr(p, "text", "") or "")[:1200],
                }
                for p in pages[:3]
            ]
            messages = self._prompt(
                lines, question, docs, web_results, answers, verified=pages_for_prompt, draft=draft_text
            )
        # il tempo del secondo passaggio parte dal modello, non dalla ricerca
        llm_started = time.perf_counter()
        text, first_ms, error = await self._stream_answer(
            sid, messages, provider, model, key, llm_started
        )
        if (error or not text) and is_context_error(error or ""):
            if await self._compact_context(lines, answers, provider, model, key, force=True):
                messages = self._prompt(
                    lines, question, docs, web_results, answers, verified=pages_for_prompt, draft=draft_text
                )
                llm_started = time.perf_counter()
                text, first_ms, error = await self._stream_answer(
                    sid, messages, provider, model, key, llm_started
                )
        if error or not text:
            await self.hub.broadcast(
                {
                    "type": "suggestion_check",
                    "id": draft_id,
                    "status": "error",
                    "error": error or "risposta vuota",
                    "ms": outcome.elapsed_ms,
                }
            )
            return

        verdict, text = _split_verdict(text)
        if not text:
            await self.hub.broadcast(
                {
                    "type": "suggestion_check",
                    "id": draft_id,
                    "status": "error",
                    "error": "verifica vuota",
                    "ms": outcome.elapsed_ms,
                }
            )
            return
        # con un verdetto esplicito non serve il confronto testuale: la verifica
        # può aggiungere dettagli senza per questo "correggere" la bozza
        changed = verdict == "correzione" if verdict else _material_change(draft_text, text)
        total_ms = int((time.perf_counter() - llm_started) * 1000)
        suggestion = {
            "id": sid,
            "text": text,
            "reason": reason,
            "question": question,
            "t": time.time(),
            "first_token_ms": first_ms,
            "total_ms": total_ms,
            "demo": False,
            "error": None,
            "phase": "verified",
            "changed": changed,
            "verdict": verdict or ("correzione" if changed else "conferma"),
            "revises": draft_id,
            "model": model.id if model else self.settings.llm_model,
            "model_label": model.label if model else self.settings.llm_model,
            "provider": provider.label if provider else "",
            "sources": self._dedupe_sources([r.to_source() for r in web_results[:5]])[:3],
            "retrieval": retrieval,
            "verification": {
                "pages": len(pages),
                "ms": outcome.elapsed_ms,
                "chars": sum(p.chars for p in pages),
                "errors": errors[:3],
            },
            "context": self._context_meta(lines),
        }
        self.suggestions.append(suggestion)
        self._log_suggestion(suggestion)
        await self.hub.broadcast({"type": "suggestion_done", "suggestion": suggestion})
        await self.hub.broadcast(
            {
                "type": "suggestion_revision",
                "draft": draft_id,
                "verified": sid,
                "changed": changed,
                "pages": len(pages),
                "ms": outcome.elapsed_ms,
            }
        )

    def _is_local_llm(self) -> bool:
        provider, _model, _key = self.llm_target()
        url = provider.base_url if provider else (self.settings.llm_base_url or "")
        return "127.0.0.1" in url or "localhost" in url

    # ------------------------------------------------------------------ fonti
    @staticmethod
    def _retrieval_query(lines: list[dict], question: str | None) -> str:
        pieces = [question or ""]
        for line in reversed(lines[-2:]):
            pieces.append(line.get("text", ""))
        return " ".join(p.strip() for p in pieces if p and p.strip())[:400]

    def _should_use_web(self, docs: list, query: str) -> bool:
        mode = self.settings.web_search_mode
        if mode == "off" or not query or not self.web.configured:
            return False
        if mode == "always":
            return True
        # fallback: solo se i documenti non coprono la domanda
        if not docs:
            return True
        return docs[0].score < WEB_FALLBACK_SCORE

    @staticmethod
    def _dedupe_sources(items: list[dict]) -> list[dict]:
        seen: set[tuple] = set()
        out: list[dict] = []
        for item in items:
            key = (item.get("kind"), item.get("path") or item.get("url") or item.get("title"))
            if key in seen:
                continue
            seen.add(key)
            out.append(item)
        return out

    def reload_sources(self) -> None:
        self.kb = KnowledgeBase(self.settings.docs_path)
        self.web = WebSearch(self.settings.tavily_key, self.settings.brave_key)

    def reindex_docs(self) -> dict:
        self.kb = KnowledgeBase(self.settings.docs_path)
        return self.kb.index().to_dict()

    def registry_snapshot(self) -> dict:
        return load_registry().public(load_keys())

    def llm_snapshot(self) -> dict:
        provider, model, key = self.llm_target()
        return {
            "ready": self.llm_ready(provider, key),
            "provider": provider.id if provider else "",
            "provider_label": provider.label if provider else "",
            "protocol": provider.protocol if provider else "openai",
            "base_url": provider.base_url if provider else self.settings.llm_base_url,
            "model": model.id if model else self.settings.llm_model,
            "model_label": model.label if model else self.settings.llm_model,
            "model_key": model.key if model else "",
            "reasoning": model.reasoning if model else "auto",
            "has_key": bool(key or self.settings.api_key),
        }

    def docs_snapshot(self) -> dict:
        try:
            return self.kb.stats().to_dict()
        except Exception as exc:  # noqa: BLE001
            log.exception("indicizzazione documentazione fallita")
            return {
                "folder": self.settings.docs_path,
                "files": 0,
                "chunks": 0,
                "chars": 0,
                "files_detail": [],
                "errors": [str(exc)],
            }

    # ------------------------------------------------------------------ simulate
    def simulate(self, which: str = "it") -> dict:
        names = {"it": "it_question.wav", "en": "en_question.wav"}
        path = FIXTURES / names.get(which, names["it"])
        if not path.exists():
            return {"ok": False, "error": f"file demo mancante: {path}"}
        if self.running:
            self.stop()
        if self._sim_thread and self._sim_thread.is_alive():
            return {"ok": False, "error": "demo già in corso"}

        # il file demo è in una lingua precisa: non dipendere dalla lingua scelta in UI
        import copy

        demo_settings = copy.copy(self.settings)
        demo_settings.language = which if which in {"it", "en"} else self.settings.language
        self.pipeline = StreamingPipeline(
            self.asr,
            demo_settings,
            emit=self.emit_threadsafe,
            on_final=self.on_final,
            models_dir=MODELS_DIR,
        )
        # il WAV demo è la voce del cliente: etichetta coerente nella trascrizione
        self.pipeline.source_label = "system"
        self.pipelines = [self.pipeline]
        self.pipeline.configure(demo_settings)
        self.pipeline.start()
        self.warmup_async()

        def _feed() -> None:
            try:
                self.set_status(f"demo: {path.name}", capture="demo")
                # velocità reale: la latenza mostrata nella demo è quella vera
                self.pipeline.feed_wav(path, speed=1.0, realtime=True)
                time.sleep(1.6)
                self.pipeline.stop()
                self.set_status("demo finita", capture="off")
                self.emit_threadsafe({"type": "demo_done", "file": path.name})
            except Exception as exc:  # noqa: BLE001
                self.emit_threadsafe({"type": "error", "scope": "demo", "message": str(exc)})

        self._sim_thread = threading.Thread(target=_feed, name="pipeline-sim", daemon=True)
        self._sim_thread.start()
        return {"ok": True, "file": path.name}

    # ------------------------------------------------------------------ snapshot
    def snapshot(self) -> dict:
        return {
            "type": "snapshot",
            "version": __version__,
            "running": self.running,
            "status": self.status_message,
            "capture_error": self.capture_error,
            "settings": self.settings.to_public(),
            "devices": list_devices(),
            "transcript": list(self.transcript)[-80:],
            "suggestions": list(self.suggestions),
            "stats": self._combined_stats(),
            "recording": self.recorder.status() if self.recorder else {"enabled": False},
            "call": self.call_log.status() if self.call_log else {"enabled": False},
            "asr": {
                "status": self.asr.status,
                "loaded": self.asr.is_ready,
                "error": self.asr.last_error,
                "model": self.settings.model,
                "models": self.asr.models_status(),
            },
            "docs": self.docs_snapshot(),
            "web": {
                "configured": self.web.configured,
                "tavily": bool(self.settings.tavily_key),
                "brave": bool(self.settings.brave_key),
                "mode": self.settings.web_search_mode,
                "deep_fetch": self.settings.deep_fetch_enabled,
                "fast_answer": self.settings.web_fast_answer,
            },
            "registry": self.registry_snapshot(),
            "llm": self.llm_snapshot(),
            "labels": _IT if self.settings.ui_language == "it" else _EN,
            "sources": self.capture.active_sources if self.capture else [],
        }


state = AppState()


@asynccontextmanager
async def lifespan(app: FastAPI):
    state.loop = asyncio.get_running_loop()
    log.info("copilota pronto su http://127.0.0.1 (modello %s)", state.settings.model)
    yield
    try:
        state.stop()
    except Exception:
        pass
    if state._sim_thread:
        state._sim_thread.join(timeout=1.0)


app = FastAPI(title="Copilota Live", version=__version__, lifespan=lifespan)
app.mount("/static", StaticFiles(directory=str(WEB_DIR)), name="static")


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(WEB_DIR / "index.html", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
async def health() -> dict:
    return {"ok": True, "version": __version__, "running": state.running}


@app.get("/api/state")
async def get_state() -> dict:
    return state.snapshot()


@app.get("/api/devices")
async def get_devices() -> dict:
    return list_devices()


@app.get("/api/docs")
async def get_docs() -> dict:
    return await asyncio.to_thread(state.docs_snapshot)


@app.post("/api/docs/reindex")
async def post_docs_reindex() -> dict:
    stats = await asyncio.to_thread(state.reindex_docs)
    state.emit({"type": "docs", "docs": stats})
    return {"ok": True, "docs": stats}


@app.post("/api/web/test")
async def post_web_test(request: Request) -> dict:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    query = (payload or {}).get("query") or "policy rimborsi assistenza clienti"
    outcome = await state.web.search(query, state.settings.web_search_max_results)
    return {
        "ok": bool(outcome.results),
        "provider": outcome.provider,
        "ms": outcome.elapsed_ms,
        "errors": outcome.errors,
        "results": [
            {"title": r.title, "url": r.url, "snippet": r.snippet, "provider": r.provider}
            for r in outcome.results[:5]
        ],
    }


@app.get("/api/registry")
async def get_registry() -> dict:
    return {"ok": True, "registry": state.registry_snapshot(), "llm": state.llm_snapshot()}


def _registry_error(message: str, status: int = 400) -> JSONResponse:
    return JSONResponse({"ok": False, "error": message}, status_code=status)


@app.post("/api/registry/providers")
async def post_registry_provider(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    if not isinstance(payload, dict):
        return _registry_error("payload non valido")
    incoming_key = str(payload.pop("api_key", "") or "").strip()
    clear_key = bool(payload.pop("clear_key", False))
    registry = load_registry()
    try:
        provider = registry.upsert_provider(payload)
    except ValueError as exc:
        return _registry_error(str(exc))
    save_registry(registry)
    if clear_key:
        save_key(provider.id, "")
    elif incoming_key and set(incoming_key) != {"•"}:
        save_key(provider.id, incoming_key)
    state.emit({"type": "settings", "settings": state.settings.to_public()})
    return JSONResponse(
        {"ok": True, "registry": registry.public(load_keys()), "llm": state.llm_snapshot()}
    )


@app.delete("/api/registry/providers/{provider_id}")
async def delete_registry_provider(provider_id: str) -> JSONResponse:
    registry = load_registry()
    try:
        if not registry.delete_provider(provider_id):
            return _registry_error("provider inesistente", 404)
    except ValueError as exc:
        return _registry_error(str(exc))
    save_registry(registry)
    return JSONResponse(
        {"ok": True, "registry": registry.public(load_keys()), "llm": state.llm_snapshot()}
    )


@app.post("/api/registry/models")
async def post_registry_model(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    if not isinstance(payload, dict):
        return _registry_error("payload non valido")
    registry = load_registry()
    try:
        entry = registry.upsert_model(payload)
    except ValueError as exc:
        return _registry_error(str(exc))
    save_registry(registry)
    return JSONResponse(
        {
            "ok": True,
            "model": entry.to_dict(),
            "registry": registry.public(load_keys()),
            "llm": state.llm_snapshot(),
        }
    )


@app.delete("/api/registry/models/{model_key:path}")
async def delete_registry_model(model_key: str) -> JSONResponse:
    registry = load_registry()
    try:
        if not registry.delete_model(model_key):
            return _registry_error("modello inesistente", 404)
    except ValueError as exc:
        return _registry_error(str(exc))
    save_registry(registry)
    return JSONResponse(
        {"ok": True, "registry": registry.public(load_keys()), "llm": state.llm_snapshot()}
    )


@app.post("/api/registry/models/delete")
async def post_registry_model_delete(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    model_key = str((payload or {}).get("key") or "").strip()
    registry = load_registry()
    try:
        if not registry.delete_model(model_key):
            return _registry_error("modello inesistente", 404)
    except ValueError as exc:
        return _registry_error(str(exc))
    save_registry(registry)
    return JSONResponse(
        {"ok": True, "registry": registry.public(load_keys()), "llm": state.llm_snapshot()}
    )


@app.post("/api/registry/active")
async def post_registry_active(request: Request) -> JSONResponse:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    key = str((payload or {}).get("model_key") or "").strip()
    registry = load_registry()
    try:
        registry.set_active(key)
    except ValueError as exc:
        return _registry_error(str(exc))
    save_registry(registry)
    state.emit({"type": "settings", "settings": state.settings.to_public()})
    return JSONResponse(
        {"ok": True, "registry": registry.public(load_keys()), "llm": state.llm_snapshot()}
    )


@app.post("/api/registry/test")
async def post_registry_test(request: Request) -> dict:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    payload = payload if isinstance(payload, dict) else {}
    registry = load_registry()
    entry = registry.model(str(payload.get("model_key") or "")) or registry.active()
    provider = registry.provider(str(payload.get("provider_id") or (entry.provider if entry else "")))
    if provider is None:
        return {"ok": False, "error": "provider non trovato", "latency_ms": 0, "reply": ""}
    model = entry if entry and entry.provider == provider.id else next(
        iter(registry.models_of(provider.id)), None
    )
    key = load_keys().get(provider.id, "")
    result = await state.llm.test(state.settings, provider=provider, model=model, api_key=key)
    return {
        "ok": result.ok,
        "latency_ms": result.latency_ms,
        "model": result.model,
        "provider": provider.label,
        "reply": result.reply,
        "error": result.error,
    }


@app.post("/api/registry/discover")
async def post_registry_discover(request: Request) -> dict:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    provider_id = str((payload or {}).get("provider_id") or "").strip()
    registry = load_registry()
    provider = registry.provider(provider_id)
    if provider is None:
        return {"ok": False, "error": "provider non trovato", "models": []}
    key = load_keys().get(provider.id, "")
    url = provider.base_url.rstrip("/") + "/models"
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get(
                url, headers=LlmClient._headers(key, provider.protocol, provider.extra_headers)
            )
        if resp.status_code >= 400:
            return {"ok": False, "error": f"HTTP {resp.status_code}: {resp.text[:200]}", "models": []}
        rows = (resp.json() or {}).get("data") or []
        ids = sorted({str(r.get("id")) for r in rows if isinstance(r, dict) and r.get("id")})
        return {"ok": True, "models": ids[:500], "count": len(ids)}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "models": []}


@app.post("/api/settings")
async def post_settings(request: Request) -> JSONResponse:
    payload = await request.json()
    if not isinstance(payload, dict):
        return JSONResponse({"ok": False, "error": "payload non valido"}, status_code=400)

    before = state.settings.to_public()
    audio_keys = (
        "source", "channel_mode", "input_device", "system_device", "gain_db",
        "record_audio", "recordings_folder", "record_segment_minutes", "call_logs", "calls_folder",
    )
    audio_before = tuple(before[key] for key in audio_keys)
    model_before = (before["model"], before["device"], before["compute_type"], before["cpu_threads"], before["language"])

    incoming_key = str(payload.pop("llm_api_key", "") or "").strip()
    clear = bool(payload.pop("clear_api_key", False))
    incoming_model_key = str(payload.pop("llm_model_key", "") or "").strip()
    incoming_tavily = str(payload.pop("tavily_api_key", "") or "").strip()
    incoming_brave = str(payload.pop("brave_api_key", "") or "").strip()
    clear_tavily = bool(payload.pop("clear_tavily_key", False))
    clear_brave = bool(payload.pop("clear_brave_key", False))
    state.settings = coerce_settings(payload, state.settings)
    registry = load_registry()
    active_provider, _active_model, _active_key = resolve(registry, load_keys())
    if incoming_model_key:
        try:
            registry.set_active(incoming_model_key)
            save_registry(registry)
        except ValueError:
            pass
    if clear:
        clear_api_key(state.settings)
        if active_provider:
            save_key(active_provider.id, "")
    elif incoming_key and set(incoming_key) != {"•"}:
        state.settings.api_key = incoming_key
        if active_provider:
            save_key(active_provider.id, incoming_key)
    if clear_tavily:
        state.settings.tavily_key = ""
    elif incoming_tavily and set(incoming_tavily) != {"•"}:
        state.settings.tavily_key = incoming_tavily
    if clear_brave:
        state.settings.brave_key = ""
    elif incoming_brave and set(incoming_brave) != {"•"}:
        state.settings.brave_key = incoming_brave
    clear_keys: set[str] = set()
    if clear:
        clear_keys.add("llm_api_key")
    if clear_tavily:
        clear_keys.add("tavily_api_key")
    if clear_brave:
        clear_keys.add("brave_api_key")
    save_settings(state.settings, clear_keys=clear_keys)

    after = state.settings.to_public()
    audio_after = tuple(after[key] for key in audio_keys)
    model_after = (after["model"], after["device"], after["compute_type"], after["cpu_threads"], after["language"])

    if state.running and audio_before != audio_after:
        state.stop()
        try:
            state.start()
        except Exception as exc:  # noqa: BLE001
            state.set_status(f"riavvio audio fallito: {exc}", capture="error")
    if model_before != model_after:
        state.warmup_async()

    docs_before = (before["docs_enabled"], before["docs_folder"], before["docs_top_k"])
    docs_after = (after["docs_enabled"], after["docs_folder"], after["docs_top_k"])
    state.reload_sources()
    if docs_before != docs_after:
        await asyncio.to_thread(state.reindex_docs)
    state.emit({"type": "docs", "docs": state.docs_snapshot()})
    state.emit({"type": "settings", "settings": after})
    return JSONResponse({"ok": True, "settings": after})


@app.post("/api/settings/reset")
async def post_settings_reset() -> JSONResponse:
    was_running = state.running
    if was_running:
        state.stop()
    state.settings = Settings()
    save_settings(state.settings)
    save_registry(default_registry())
    state.reload_sources()
    await asyncio.to_thread(state.reindex_docs)
    state.warmup_async()
    if was_running:
        try:
            state.start()
        except Exception as exc:  # noqa: BLE001
            state.set_status(f"riavvio audio fallito: {exc}", capture="error")
    state.emit({"type": "settings", "settings": state.settings.to_public()})
    return JSONResponse({"ok": True, "settings": state.settings.to_public()})


@app.post("/api/start")
async def post_start() -> JSONResponse:
    try:
        result = state.start()
        return JSONResponse({"ok": True, **result})
    except Exception as exc:  # noqa: BLE001
        return JSONResponse({"ok": False, "error": str(exc)}, status_code=500)


@app.post("/api/stop")
async def post_stop() -> dict:
    return state.stop()


@app.post("/api/ask")
async def post_ask(request: Request) -> dict:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    question = (payload or {}).get("question") or None
    if state._debounce:
        state._debounce.cancel()
        state._debounce = None
    state.suggestion_task = asyncio.create_task(state.run_suggestion(reason="manual", question=question))
    return {"ok": True}


@app.post("/api/llm/test")
async def post_llm_test() -> dict:
    provider, model, key = state.llm_target()
    result = await state.llm.test(state.settings, provider=provider, model=model, api_key=key)
    return {
        "ok": result.ok,
        "latency_ms": result.latency_ms,
        "model": result.model,
        "reply": result.reply,
        "error": result.error,
    }


@app.get("/api/asr/models")
async def get_asr_models() -> dict:
    return {
        "ok": True,
        "default": DEFAULT_MODEL,
        "active": state.settings.model,
        "models": await asyncio.to_thread(state.asr.models_status),
    }


@app.post("/api/asr/download")
async def post_asr_download(request: Request) -> JSONResponse:
    """Scarica i pesi di un modello senza cambiare quello in uso."""
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    model_id = str((payload or {}).get("model") or "").strip()
    if not asr_models.is_valid(model_id):
        return JSONResponse({"ok": False, "error": "modello sconosciuto"}, status_code=400)
    if state._download_thread and state._download_thread.is_alive():
        return JSONResponse({"ok": False, "error": "download già in corso"}, status_code=409)
    spec = asr_models.get(model_id)
    settings = state.settings

    def _run() -> None:
        state.set_status(f"scarico {spec.label}…", asr="loading")
        try:
            elapsed = state.asr.download(
                model_id, settings, progress=lambda m: state.set_status(m, asr="loading")
            )
            state.set_status(f"{spec.label} scaricato in {elapsed:.0f}s", asr=state.asr.status)
        except Exception as exc:  # noqa: BLE001
            log.exception("download modello fallito")
            state.set_status(f"download {spec.label} fallito: {exc}", asr="error")
        finally:
            state.emit_threadsafe({"type": "asr_models", "models": state.asr.models_status()})

    state._download_thread = threading.Thread(target=_run, name="asr-download", daemon=True)
    state._download_thread.start()
    return JSONResponse({"ok": True, "model": model_id})


@app.post("/api/asr/warmup")
async def post_warmup() -> dict:
    state.warmup_async()
    return {"ok": True}


@app.post("/api/simulate")
async def post_simulate(request: Request) -> dict:
    try:
        payload = await request.json()
    except Exception:  # noqa: BLE001
        payload = {}
    return state.simulate((payload or {}).get("lang", "it"))


@app.post("/api/reset")
async def post_reset() -> dict:
    state.transcript.clear()
    state.suggestions.clear()
    state._reset_context()
    if state.pipeline:
        state.pipeline.stats.update({"segments": 0, "words": 0, "avg_final_ms": 0.0, "avg_rtf": 0.0})
    state.emit({"type": "cleared"})
    return {"ok": True}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket) -> None:
    await ws.accept()
    queue = await state.hub.register(ws)
    await ws.send_json(state.snapshot())

    async def sender() -> None:
        try:
            while True:
                event = await queue.get()
                await ws.send_text(json.dumps(event, ensure_ascii=False))
        except (WebSocketDisconnect, RuntimeError):
            pass

    send_task = asyncio.create_task(sender())
    try:
        while True:
            message = await ws.receive_text()
            if message == "ping":
                await ws.send_text(json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        send_task.cancel()
        await state.hub.unregister(ws)


def run(host: str = "127.0.0.1", port: int = 8760) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s — %(message)s")
    uvicorn.run(app, host=host, port=port, log_level="warning")


if __name__ == "__main__":
    run()
