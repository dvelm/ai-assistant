"""Client LLM compatibile OpenAI + costruzione del prompt + modalità demo.

Nessuna dipendenza dall'SDK OpenAI: solo httpx e SSE, così lo stesso client va bene
per OpenAI, Groq, OpenRouter, Ollama, LM Studio e llama.cpp server.
"""

from __future__ import annotations

import json
import logging
import re
import time
from dataclasses import dataclass
from typing import AsyncIterator, Iterable

import httpx

log = logging.getLogger(__name__)


class LlmError(RuntimeError):
    """Errore leggibile da mostrare all'utente, non uno stack trace."""


@dataclass
class LlmTestResult:
    ok: bool
    latency_ms: int
    model: str
    reply: str = ""
    error: str = ""


# --------------------------------------------------------------------- helpers
_IT_QUESTION_STARTS = (
    "come",
    "cosa",
    "quando",
    "dove",
    "perché",
    "perche",
    "chi",
    "quanto",
    "quanta",
    "quanti",
    "quante",
    "quale",
    "quali",
    "potete",
    "potrebbe",
    "può",
    "puo",
    "posso",
    "sapete",
    "avete",
    "mi può",
    "mi puo",
    "mi sa dire",
    "vorrei sapere",
    "è possibile",
    "e possibile",
)
_EN_QUESTION_STARTS = (
    "what",
    "when",
    "where",
    "why",
    "how",
    "who",
    "which",
    "can you",
    "could you",
    "would you",
    "do you",
    "did you",
    "is there",
    "are there",
    "will you",
    "i would like to know",
    "i'd like to know",
)


_IT_QUESTION_ANY = re.compile(
    r"\b(potete|potrebbe|potrei|potreste|puoi|puo|può|posso|sapete|saprebbe|avete|dove|quando|perche|perché|"
    r"quanto|quanta|quanti|quante|quale|quali|come|cosa|"
    r"mi confermate|mi confermi|mi conferma|confermate|confermi|"
    r"mi potete|mi potrebbe|vorrei sapere|vorrei capire|avrei bisogno|mi serve|mi servirebbe|"
    r"e possibile|è possibile|rientra|e coperto|è coperto|e coperta|è coperta|coperto dalla garanzia|coperta dalla garanzia)\b",
    re.IGNORECASE,
)
_EN_QUESTION_ANY = re.compile(
    r"\b(can you|could you|would you|do you|did you|what|when|where|why|how|who|which|"
    r"is there|are there|will you)\b",
    re.IGNORECASE,
)


def is_question(text: str, language: str = "auto") -> bool:
    cleaned = (text or "").strip()
    if not cleaned:
        return False
    if "?" in cleaned:
        return True
    low = cleaned.lower()
    # app multilingua: controlliamo entrambe le lingue, non solo quella impostata
    if low.startswith(_IT_QUESTION_STARTS) or low.startswith(_EN_QUESTION_STARTS):
        return True
    if _IT_QUESTION_ANY.search(cleaned) or _EN_QUESTION_ANY.search(cleaned):
        return True
    return False


def _fmt_ts(seconds: float) -> str:
    seconds = max(0, int(seconds))
    return f"{seconds // 60:02d}:{seconds % 60:02d}"


def format_transcript(lines: Iterable[dict], limit: int | None = None) -> str:
    rows = list(lines)
    if limit:
        rows = rows[-limit:]
    out = []
    for row in rows:
        speaker = row.get("speaker") or "Interlocutore"
        out.append(f"[{_fmt_ts(row.get('t', 0))}] {speaker}: {row.get('text', '').strip()}")
    return "\n".join(out)


# ------------------------------------------------------------------ contesto
ANSWER_TAIL = 6
ANSWER_EXCERPT_CHARS = 900
DEFAULT_CONTEXT_TOKENS = 16000
CONTEXT_RESERVE_TOKENS = 1200
COMPACT_LIMIT_CHARS = 3000

_CONTEXT_ERROR_RE = re.compile(
    r"(context length|context_length|context window|maximum context|too many tokens|"
    r"reduce the length|token limit|prompt is too long|exceeds the model|413)",
    re.IGNORECASE,
)


def estimate_tokens(text: str) -> int:
    """Stima prudente: in italiano un token vale circa 3,5 caratteri."""
    return max(1, int(len(text or "") / 3.5) + 1)


def messages_tokens(messages: list[dict]) -> int:
    return sum(estimate_tokens(m.get("content") or "") for m in messages)


def context_budget(settings, model=None) -> int:
    """Token disponibili per il prompt: finestra del modello meno l'uscita."""
    total = int(getattr(model, "context_length", 0) or 0)
    if total <= 0:
        total = DEFAULT_CONTEXT_TOKENS
    out = int(getattr(model, "max_tokens", 0) or getattr(settings, "llm_max_tokens", 320))
    return max(1600, total - out - CONTEXT_RESERVE_TOKENS)


def is_context_error(message: str | None) -> bool:
    return bool(message and _CONTEXT_ERROR_RE.search(message))


def _field(obj, name: str, default: str = "") -> str:
    if isinstance(obj, dict):
        return str(obj.get(name) or default)
    return str(getattr(obj, name, default) or default)


def build_messages(
    settings,
    lines: list[dict],
    question: str | None = None,
    docs: list | None = None,
    web: list | None = None,
    verified: list | None = None,
    draft: str | None = None,
    summary: str | None = None,
    answers: list[dict] | None = None,
    context_from: int = 0,
) -> list[dict]:
    """Costruisce il prompt con la conversazione, i documenti e i risultati web.

    La trascrizione arriva intera dall'inizio della chiamata. Quando il contesto
    è stato compattato, ``summary`` sostituisce i turni vecchi e gli ultimi
    ``llm_context_lines`` restano in chiaro. ``answers`` porta le risposte già
    date, così il modello resta coerente con quello che l'operatore ha letto.
    """
    rows = list(lines)
    if summary:
        # il riassunto copre le righe prima di context_from; il resto va intero,
        # così nessun turno resta fuori tra il riassunto e gli ultimi turni
        recent = format_transcript(rows[max(0, int(context_from)):])
        parts = [
            "CONTESTO COMPATTATO DEI TURNI PRECEDENTI (contiene i dati raccolti fin qui):\n"
            + summary.strip(),
            "TURNI NON ANCORA COMPATTATI (testo integrale):\n" + (recent or "(nessuno)"),
        ]
    else:
        transcript = format_transcript(rows) or "(nessuna trascrizione disponibile)"
        parts = [f"TRASCRIZIONE DELLA CHIAMATA (dall'inizio della chiamata, senza tagli):\n{transcript}"]
    if answers:
        old = [a for a in answers if str(a.get("text") or "").strip()][-ANSWER_TAIL:]
        blocks = []
        for index, item in enumerate(old, start=1):
            head = f"[R{index}]"
            question_txt = str(item.get("question") or "").strip()
            if question_txt:
                head += f" domanda dell'operatore: {question_txt}"
            blocks.append(head + "\n" + str(item.get("text") or "").strip()[:ANSWER_EXCERPT_CHARS])
        parts.append(
            "RISPOSTE GIÀ DATE IN QUESTA CHIAMATA (mantieni la continuità: non contraddirle "
            "e non ripetere ciò che è ancora valido):\n" + "\n\n".join(blocks)
        )
    if question:
        parts.append(f"DOMANDA DELL'OPERATORE:\n{question.strip()}")

    if docs:
        blocks = []
        for index, doc in enumerate(docs[:6], start=1):
            title = _field(doc, "title", "documento")
            path = _field(doc, "path")
            name = path.replace("\\", "/").rsplit("/", 1)[-1] if path else ""
            page = _field(doc, "page")
            label = f"{title}" + (f" — {name}" if name else "") + (f" — p. {page}" if page else "")
            blocks.append(f"[D{index}] {label}\n{_field(doc, 'text')[:1100]}")
        parts.append("FONTI INTERNE (documentazione aziendale, fonte primaria):\n" + "\n\n".join(blocks))

    if web:
        blocks = []
        for index, row in enumerate(web[:5], start=1):
            title = _field(row, "title", "risultato")
            url = _field(row, "url")
            blocks.append(f"[W{index}] {title}\n{url}\n{_field(row, 'snippet')[:350]}")
        parts.append(
            "RISULTATI WEB (non verificati: non sono policy aziendali, usali solo se le fonti interne non bastano):\n"
            + "\n\n".join(blocks)
        )

    if draft and verified:
        parts.append(
            "BOZZA DA VERIFICARE (risposta rapida già mostrata all'operatore, non ancora confermata):\n"
            + draft.strip()[:2000]
        )

    if verified:
        blocks = []
        for index, page in enumerate(verified[:5], start=1):
            title = _field(page, "title", "pagina")
            url = _field(page, "url")
            text = _field(page, "text")[:2600]
            blocks.append(f"[W{index}] {title}\n{url}\nTESTO ESTRATTO DALLA PAGINA:\n{text}")
        parts.append(
            "PAGINE WEB VERIFICATE (testo scaricato ora dalle URL qui sopra):\n"
            + "\n\n".join(blocks)
        )

    if docs or web or verified:
        parts.append(
            "REGOLE DI FONTE:\n"
            "- Preferisci sempre le FONTI INTERNE.\n"
            "- Cita le fonti che usi con [D1], [D2] oppure [W1], [W2].\n"
            "- Se la risposta non è né nelle fonti interne né nei risultati web, scrivi NON SO e indica cosa chiedere.\n"
            "- Non inventare procedure, importi o tempistiche che non leggi nelle fonti."
        )
        if verified:
            parts.append(
                "VERIFICA:\n"
                "- Il testo estratto dalle pagine è la verità: se contraddice i frammenti, prevale.\n"
                "- Conferma solo ciò che le pagine dicono davvero; se non basta, scrivi NON SO.\n"
                "- Non citare una pagina come prova di un dato che non contiene."
            )
            if draft:
                parts.append(
                    "VERIFICA DELLA BOZZA:\n"
                    "- Confronta la bozza con le fonti interne e con le pagine verificate.\n"
                    "- Prima riga obbligatoria: 'VERDETTO: CONFERMA' se i dati della bozza sono corretti, anche quando le fonti aggiungono dettagli o precisazioni.\n"
                    "- 'VERDETTO: CORREZIONE' solo se la bozza afferma un dato sbagliato (numero, importo, policy o procedura).\n"
                    "- La risposta finale deve essere completa: tutte le sezioni della bozza (COSA DIRE, "
                    "COSA FARE con la lista numerata dei passi, DA CHIEDERE), anche quando le fonti non le toccano.\n"
                    "- Non riassumere e non accorciare: se la bozza contiene una lista di cose da fare, "
                    "la risposta finale deve riportarla completa e aggiornata.\n"
                    "- Se CONFERMA: mantieni intatta la bozza e aggiungi solo dettagli utili dalle fonti.\n"
                    "- Se CORREZIONE: scrivi la risposta corretta, con la stessa struttura completa.\n"
                    "- Dopo la prima riga usa il formato COSA DIRE / COSA FARE / DA CHIEDERE."
                )

    lang_name = {"it": "italiano", "en": "English", "auto": "stessa lingua del cliente"}.get(
        settings.language, "italiano"
    )
    parts.append(f"Rispondi in {lang_name}. Segui il formato richiesto, senza preamboli.")
    return [
        {"role": "system", "content": settings.llm_system_prompt.strip()},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


# ------------------------------------------------------------------ compattazione
COMPACT_SYSTEM_PROMPT = (
    "Sei un compressore di contesto per una chiamata di assistenza clienti. "
    "Unisci il riassunto esistente con i nuovi turni. Mantieni tutti i dati concreti: "
    "nomi, numeri di ordine o pratica, importi, date, prodotti, richieste del cliente, "
    "risposte già date, domande aperte e cose ancora da fare. Non inventare nulla. "
    "Scrivi in italiano, elenco puntato compatto, massimo {limit} caratteri."
)


def build_compaction_messages(
    settings,
    summary: str,
    lines: list[dict],
    answers: list[dict] | None = None,
    limit_chars: int = COMPACT_LIMIT_CHARS,
) -> list[dict]:
    parts = []
    if summary.strip():
        parts.append("RIASSUNTO ESISTENTE:\n" + summary.strip())
    parts.append("NUOVI TURNI DA AGGIUNGERE:\n" + (format_transcript(lines) or "(nessuno)"))
    old = [a for a in (answers or []) if str(a.get("text") or "").strip()][-8:]
    if old:
        blocks = []
        for item in old:
            text = " ".join(str(item.get("text") or "").split())[:500]
            blocks.append(f"- {text}")
        parts.append("RISPOSTE GIÀ DATE (tienile nel riassunto):\n" + "\n".join(blocks))
    parts.append(f"Riscrivi un unico riassunto, massimo {limit_chars} caratteri, senza commenti.")
    return [
        {"role": "system", "content": COMPACT_SYSTEM_PROMPT.format(limit=limit_chars)},
        {"role": "user", "content": "\n\n".join(parts)},
    ]


def mechanical_compact(
    summary: str,
    lines: list[dict],
    answers: list[dict] | None = None,
    limit_chars: int = COMPACT_LIMIT_CHARS,
) -> str:
    """Ripiego senza LLM: testo compatto dei turni e delle risposte già date."""
    parts = [summary.strip()] if summary.strip() else []
    for line in lines:
        text = " ".join(str(line.get("text") or "").split())
        if not text:
            continue
        parts.append(f"- [{_fmt_ts(line.get('t', 0))}] {line.get('speaker') or 'Interlocutore'}: {text[:160]}")
    for item in [a for a in (answers or []) if str(a.get("text") or "").strip()][-6:]:
        text = " ".join(str(item.get("text") or "").split())
        parts.append(f"- Risposta già data: {text[:160]}")
    out = "\n".join(parts)
    if len(out) <= limit_chars:
        return out
    return "…" + out[-limit_chars:]


# --------------------------------------------------------------------- client
class LlmClient:
    def __init__(self, timeout_s: float = 90.0, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self.timeout = httpx.Timeout(connect=10.0, read=timeout_s, write=20.0, pool=10.0)
        self.transport = transport

    @staticmethod
    def _endpoint(base_url: str, protocol: str = "openai") -> str:
        base = (base_url or "").strip().rstrip("/")
        if not base:
            raise LlmError("Base URL mancante nelle impostazioni LLM.")
        suffix = "/messages" if protocol == "anthropic" else "/chat/completions"
        if base.endswith(suffix):
            return base
        return base + suffix

    @staticmethod
    def _headers(api_key: str, protocol: str = "openai", extra: dict | None = None) -> dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "text/event-stream"}
        if protocol == "anthropic":
            headers["anthropic-version"] = "2023-06-01"
            if api_key:
                headers["x-api-key"] = api_key
        elif api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        for name, value in (extra or {}).items():
            if name and value:
                headers[str(name)] = str(value)
        return headers

    @staticmethod
    def _payload(
        settings,
        messages: list[dict],
        protocol: str,
        model_id: str,
        max_tokens: int,
        stream: bool,
        reasoning: str = "auto",
        reasoning_supported: bool = False,
    ) -> dict:
        if protocol == "anthropic":
            system = "\n\n".join(m["content"] for m in messages if m.get("role") == "system")
            chat = [m for m in messages if m.get("role") != "system"]
            payload = {
                "model": model_id,
                "max_tokens": max_tokens,
                "messages": chat,
                "temperature": min(1.0, float(settings.llm_temperature)),
                "stream": stream,
            }
            if system:
                payload["system"] = system
            return payload
        payload = {
            "model": model_id,
            "messages": messages,
            "temperature": float(settings.llm_temperature),
            "max_tokens": max_tokens,
            "stream": stream,
        }
        if reasoning_supported and reasoning in {"off", "on"}:
            payload["reasoning"] = {"enabled": reasoning == "on"}
        return payload

    async def stream(
        self,
        settings,
        messages: list[dict],
        provider=None,
        model=None,
        api_key: str | None = None,
    ) -> AsyncIterator[str]:
        protocol = getattr(provider, "protocol", None) or settings.llm_protocol or "openai"
        base_url = getattr(provider, "base_url", None) or settings.llm_base_url
        model_id = getattr(model, "id", None) or settings.llm_model
        key = settings.api_key if api_key is None else api_key
        local = "127.0.0.1" in (base_url or "") or "localhost" in (base_url or "")
        needs_key = bool(getattr(provider, "needs_key", True))
        if needs_key and not key and not local:
            raise LlmError("Nessuna API key per il provider attivo. Apri Impostazioni → Provider e incolla la chiave.")
        url = self._endpoint(base_url, protocol)
        max_tokens = int(getattr(model, "max_tokens", 0) or settings.llm_max_tokens)
        payload = self._payload(
            settings,
            messages,
            protocol,
            model_id,
            max_tokens,
            True,
            reasoning=getattr(model, "reasoning", "auto"),
            reasoning_supported=bool(getattr(provider, "supports_reasoning_toggle", False)),
        )
        headers = self._headers(key, protocol, getattr(provider, "extra_headers", None))
        try:
            async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code >= 400:
                        body = (await resp.aread()).decode("utf-8", "replace")[:600]
                        raise LlmError(f"HTTP {resp.status_code} da {url}: {body}")
                    async for line in resp.aiter_lines():
                        token = self._parse_line(line, protocol)
                        if token:
                            yield token
        except httpx.HTTPError as exc:
            raise LlmError(f"Connessione a {url} fallita: {exc}") from exc

    @staticmethod
    def _parse_line(line: str, protocol: str = "openai") -> str | None:
        if not line:
            return None
        line = line.strip()
        if line.startswith(":"):
            return None
        if line.startswith("data:"):
            line = line[5:].strip()
        if not line or line == "[DONE]":
            return None
        try:
            data = json.loads(line)
        except json.JSONDecodeError:
            return None
        if not isinstance(data, dict):
            return None
        if data.get("error"):
            message = data["error"].get("message") if isinstance(data["error"], dict) else str(data["error"])
            raise LlmError(f"Errore dal provider: {message}")
        if protocol == "anthropic" or data.get("type"):
            if data.get("type") == "content_block_delta":
                delta = data.get("delta") or {}
                return delta.get("text") or None
            if data.get("type") == "message_delta":
                return None
            if data.get("type") == "error":
                message = (data.get("error") or {}).get("message") or "errore Anthropic"
                raise LlmError(f"Errore dal provider: {message}")
            return None
        try:
            choice = (data.get("choices") or [{}])[0]
            delta = choice.get("delta") or {}
            content = delta.get("content")
            if content is None:
                content = choice.get("text")
            if content is None:
                content = (choice.get("message") or {}).get("content")
            return content or None
        except (AttributeError, IndexError, TypeError):
            return None

    async def test(
        self,
        settings,
        provider=None,
        model=None,
        api_key: str | None = None,
    ) -> LlmTestResult:
        protocol = getattr(provider, "protocol", None) or settings.llm_protocol or "openai"
        base_url = getattr(provider, "base_url", None) or settings.llm_base_url
        model_id = getattr(model, "id", None) or settings.llm_model
        key = settings.api_key if api_key is None else api_key
        url = self._endpoint(base_url, protocol)
        max_tokens = int(getattr(model, "max_tokens", 0) or settings.llm_max_tokens)
        messages = [
            {"role": "system", "content": "Rispondi solo con la parola OK."},
            {"role": "user", "content": "Test di connessione."},
        ]
        payload = self._payload(
            settings,
            messages,
            protocol,
            model_id,
            max(8, min(64, max_tokens)),
            False,
            reasoning=getattr(model, "reasoning", "auto"),
            reasoning_supported=bool(getattr(provider, "supports_reasoning_toggle", False)),
        )
        headers = self._headers(key, protocol, getattr(provider, "extra_headers", None))
        t0 = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(connect=10.0, read=40.0, write=10.0, pool=10.0)) as client:
                resp = await client.post(url, headers=headers, json=payload)
            ms = int((time.perf_counter() - t0) * 1000)
            if resp.status_code >= 400:
                return LlmTestResult(False, ms, model_id, error=f"HTTP {resp.status_code}: {resp.text[:400]}")
            data = resp.json()
            if protocol == "anthropic":
                blocks = data.get("content") or []
                reply = "".join(b.get("text", "") for b in blocks if isinstance(b, dict))
            else:
                choice = (data.get("choices") or [{}])[0]
                reply = (choice.get("message") or {}).get("content") or choice.get("text") or ""
            return LlmTestResult(True, ms, model_id, reply=str(reply).strip()[:200])
        except Exception as exc:  # noqa: BLE001
            ms = int((time.perf_counter() - t0) * 1000)
            return LlmTestResult(False, ms, model_id, error=str(exc))


# ----------------------------------------------------------------- demo mode
_ENTITY_RE = re.compile(
    r"\b(?:ordine|order|pratica|ticket|fattura|invoice|contratto|contract|iban|tracking)\s*"
    r"(?:n(?:umero)?[.°:]?|number|#|:)?\s*([A-Z0-9][A-Z0-9\-]{2,})",
    re.IGNORECASE,
)
_NUMBER_RE = re.compile(r"\b\d[\d.,]{2,}\b")


def extract_entities(text: str) -> list[str]:
    found: list[str] = []
    for match in _ENTITY_RE.finditer(text or ""):
        value = match.group(0).strip()
        if value.lower() not in {f.lower() for f in found}:
            found.append(value)
    joined = " ".join(found)
    for match in _NUMBER_RE.finditer(text or ""):
        value = match.group(0)
        # il numero è già dentro "ordine 48213": non ripeterlo
        if value in joined:
            continue
        found.append(value)
    return found[:4]


def demo_suggestion(lines: list[dict], language: str = "it") -> str:
    """Risposta locale senza LLM: serve a testare UI e flusso, non è intelligenza."""
    last = (lines[-1] if lines else {}) or {}
    text = (last.get("text") or "").strip()
    entities = extract_entities(text)
    en = language == "en"

    if en:
        say = "Let me check that for you right away and confirm the details on my side."
        todo = ["Verify the caller's identity", "Open the record mentioned in the call"]
        ask = "Could you confirm the reference number?"
    else:
        say = "Certo, verifico subito e le confermo i dettagli dalla mia parte."
        todo = ["Verifica l'identità del chiamante", "Apri la pratica citata nella chiamata"]
        ask = "Mi conferma il numero di riferimento?"

    if entities:
        ref = ", ".join(entities)
        say = (f"Ho preso nota di {ref}: lo verifico adesso e le confermo l'esito." if not en
               else f"I've noted {ref} — let me check it now and confirm.")
        ask = "-"
    if text.endswith("?"):
        todo.append("Rispondi alla domanda usando solo dati verificati" if not en else "Answer using verified data only")

    head = "COSA DIRE" if not en else "WHAT TO SAY"
    body = "COSA FARE" if not en else "WHAT TO DO"
    tail = "DA CHIEDERE" if not en else "ASK"
    todo_txt = "\n".join(f"{i + 1}. {item}" for i, item in enumerate(todo))
    return f"{head}: {say}\n{body}:\n{todo_txt}\n{tail}: {ask}\n\n[DEMO — nessuna API key: suggerimento locale, non generato da un LLM]"
