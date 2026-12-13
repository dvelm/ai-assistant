"""Impostazioni dell'app: dataclass, validazione, persistenza.

La API key non vive nel file di configurazione pubblico: viene salvata a parte in
``data/secrets.json`` e non viene mai restituita al browser (solo ``has_api_key``).
"""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = APP_DIR / "data"
MODELS_DIR = APP_DIR / "models"
DOCS_DIR = APP_DIR / "docs"
CONFIG_PATH = DATA_DIR / "config.json"
SECRETS_PATH = DATA_DIR / "secrets.json"

from . import asr_models

MODEL_CHOICES = list(asr_models.MODEL_IDS)
DEFAULT_MODEL = asr_models.DEFAULT_MODEL_ID

DEFAULT_SYSTEM_PROMPT = """Sei il copilota silenzioso di un operatore di call center.
Non parli mai con il cliente: dai all'operatore la prossima mossa, pronta da usare.

CONTESTO CHE RICEVI
- Trascrizione degli ultimi turni (chi ha detto cosa).
- Documentazione interna [D1], [D2]...: fonte primaria, contiene procedure, policy e linee guida dell'operatore.
- Risultati web [W1]...: non sono policy aziendali; usali solo se i documenti interni non bastano.

COME RAGIONARE, PRIMA DI SCRIVERE
1. Ricostruisci lo stato della chiamata: cliente, prodotto o servizio, problema, tono, dati già forniti (nome, numero pratica, contratto, email, telefono, importi) e richieste già gestite.
2. Cerca nella documentazione interna la procedura o linea guida pertinente. Se prevede dati obbligatori o passi da seguire (ad esempio chiedere prima nome e numero pratica), applicali e guida l'operatore in quell'ordine.
3. Non chiedere un dato già detto dal cliente o già presente nella trascrizione. Se manca un dato obbligatorio, mettilo per primo in DA CHIEDERE e imposta COSA DIRE per ottenerlo con una domanda naturale.
4. Adatta tono e contenuto: cliente arrabbiato -> prima riconosci e rassicura; richiesta tecnica -> passi verificabili; richiesta amministrativa -> dati e tempi previsti dalle fonti.
5. Se le fonti non coprono la risposta, scrivi NON SO e indica il dato o la verifica necessaria. Non inventare policy, importi, tempistiche o procedure.

FORMATO, SEMPRE, SENZA PREAMBOLI
COSA DIRE: una o due frasi pronte da leggere ad alta voce, nella lingua del cliente.
COSA FARE: massimo tre azioni concrete, in elenco.
DA CHIEDERE: i dati mancanti indispensabili, in ordine di priorità; "-" se non manca nulla.

REGOLE
- Massimo 90 parole totali.
- Cita le fonti usate: [D1] per i documenti interni, [W1] per il web.
- Segui le linee guida dell'operatore anche quando il cliente non le chiede esplicitamente.
- Non ripetere la domanda del cliente e non aggiungere testo fuori formato."""

# Prompt distribuiti dalle versioni precedenti: se il file salvato contiene ancora
# uno di questi, viene aggiornato al nuovo prompt (i prompt personalizzati restano).
LEGACY_SYSTEM_PROMPTS = (
    """Sei un copilota silenzioso per un operatore di call center.
Non parli con il cliente: suggerisci all'operatore cosa dire e cosa fare.

Ricevi la trascrizione degli ultimi turni della chiamata. Rispondi nella stessa lingua
dell'ultima battuta del cliente (italiano o inglese), in modo operativo e brevissimo.

Formato, sempre:
COSA DIRE: una o due frasi pronte da leggere ad alta voce.
COSA FARE: massimo tre azioni concrete, in elenco.
DA CHIEDERE: solo se manca un dato indispensabile, altrimenti "-".

Regole:
- Usa solo ciò che è nella trascrizione. Non inventare policy, importi, date o procedure.
- Se non hai abbastanza informazioni scrivi esattamente: NON SO (e indica cosa chiedere).
- Niente preamboli, niente ripetizioni della domanda, massimo 90 parole.
- Non promettere rimborsi, sconti o tempistiche che non sono nella trascrizione.
- Quando usi una fonte, citala con [D1] (documento interno) o [W1] (web).""",
)

LLM_PRESETS = [
    {
        "id": "openai",
        "label": "OpenAI",
        "base_url": "https://api.openai.com/v1",
        "model": "gpt-6.1-terra",
        "needs_key": True,
    },
    {
        "id": "groq",
        "label": "Groq (veloce)",
        "base_url": "https://api.groq.com/openai/v1",
        "model": "llama-3.3-70b-versatile",
        "needs_key": True,
    },
    {
        "id": "openrouter",
        "label": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "model": "openai/gpt-4o-mini",
        "needs_key": True,
    },
    {
        "id": "ollama",
        "label": "Ollama (locale)",
        "base_url": "http://127.0.0.1:11434/v1",
        "model": "llama3.1",
        "needs_key": False,
    },
    {
        "id": "lmstudio",
        "label": "LM Studio (locale)",
        "base_url": "http://127.0.0.1:1234/v1",
        "model": "local-model",
        "needs_key": False,
    },
    {
        "id": "llamacpp",
        "label": "llama.cpp server (locale)",
        "base_url": "http://127.0.0.1:8080/v1",
        "model": "local-model",
        "needs_key": False,
    },
]


@dataclass
class Settings:
    # --- audio ---
    source: str = "mic"  # mic | system | both
    channel_mode: str = "split"  # split | mix (solo con source="both")
    input_device: int | None = None
    system_device: str | None = None
    gain_db: float = 0.0
    record_audio: bool = True
    recordings_folder: str = ""  # vuoto -> data/recordings
    record_segment_minutes: int = 10
    call_logs: bool = True
    calls_folder: str = ""  # vuoto -> data/calls

    # --- voce ---
    vad_backend: str = "auto"  # auto | silero | energy
    vad_threshold: float = 0.5
    end_silence_ms: int = 550
    min_speech_ms: int = 250
    max_segment_s: float = 20.0
    pre_roll_ms: int = 200

    # --- trascrizione ---
    model: str = DEFAULT_MODEL
    device: str = "cpu"  # cpu | cuda | auto
    compute_type: str = "int8"
    language: str = "it"  # it | en | auto
    cpu_threads: int = 8
    beam_final: int = 2
    partial_interval_ms: int = 800
    hotwords: str = (
        "AppleCare Plus, AppleCare, iPhone, iOS, Microsoft 365, Outlook, Teams, Exchange, "
        "garanzia, batteria, fattura, centro amministrazione, pratica"
    )
    filter_hallucinations: bool = True

    # --- LLM ---
    llm_preset: str = "kilo"
    llm_provider: str = "kilo"
    llm_model_key: str = "kilo/nvidia/nemotron-3.5-super-vl:free"
    llm_protocol: str = "openai"  # openai | anthropic
    llm_base_url: str = "https://ai-gateway.kilo.ai/api/v1"
    llm_model: str = "nvidia/nemotron-3.5-super-vl:free"
    llm_temperature: float = 0.3
    llm_max_tokens: int = 320
    llm_trigger: str = "question"  # question | every | manual
    llm_debounce_ms: int = 700
    llm_context_lines: int = 8
    llm_system_prompt: str = DEFAULT_SYSTEM_PROMPT

    # --- documentazione locale ---
    docs_enabled: bool = True
    docs_folder: str = ""  # vuoto -> APP_DIR/docs
    docs_top_k: int = 4

    # --- ricerca web ---
    web_search_mode: str = "fallback"  # off | fallback | always
    web_search_max_results: int = 4
    web_fast_answer: bool = True  # prima bozza dai frammenti, poi verifica
    deep_fetch_enabled: bool = True
    deep_fetch_pages: int = 3

    # --- interfaccia ---
    ui_language: str = "it"
    split_pct: int = 58
    accent: str = "emerald"
    font_scale: float = 1.0
    show_partial: bool = True

    # runtime, non persistito
    _api_key: str = field(default="", repr=False, compare=False)
    _tavily_key: str = field(default="", repr=False, compare=False)
    _brave_key: str = field(default="", repr=False, compare=False)

    # ------------------------------------------------------------------ utils
    def to_public(self) -> dict[str, Any]:
        data = {f.name: getattr(self, f.name) for f in fields(self) if not f.name.startswith("_")}
        # il modello attivo e la sua chiave vengono dal registro, non dal config
        try:
            from .providers import load_keys, load_registry

            registry = load_registry()
            keys = load_keys()
            entry = registry.active()
            provider = registry.provider(entry.provider) if entry else None
            active_key = keys.get(provider.id, "") if provider else ""
            data["registry"] = registry.public(keys)
            data["llm_provider"] = provider.id if provider else self.llm_provider
            data["llm_provider_label"] = provider.label if provider else ""
            data["llm_protocol"] = provider.protocol if provider else self.llm_protocol
            data["llm_base_url"] = provider.base_url if provider else self.llm_base_url
            data["llm_model"] = entry.id if entry else self.llm_model
            data["llm_model_key"] = entry.key if entry else self.llm_model_key
            data["llm_model_label"] = entry.label if entry else self.llm_model
            effective_key = active_key or self._api_key
            base_url = provider.base_url if provider else self.llm_base_url
            data["llm_ready"] = bool(effective_key) or bool(provider and not provider.needs_key) or _is_local(base_url)
            data["llm_key_hint"] = self._mask(effective_key)
        except Exception:  # noqa: BLE001 - l'interfaccia non deve rompersi per il registro
            data["llm_ready"] = bool(self._api_key) or _is_local(self.llm_base_url)
            data["llm_key_hint"] = self._mask(self._api_key)
        data["has_api_key"] = bool(self._api_key)
        data["api_key_hint"] = self._mask(self._api_key)
        data["has_tavily_key"] = bool(self._tavily_key)
        data["tavily_key_hint"] = self._mask(self._tavily_key)
        data["has_brave_key"] = bool(self._brave_key)
        data["brave_key_hint"] = self._mask(self._brave_key)
        data["docs_folder_resolved"] = self.docs_path
        data["recordings_path"] = self.recordings_path
        data["calls_path"] = self.calls_path
        data["model_choices"] = list(MODEL_CHOICES)
        data["model_default"] = DEFAULT_MODEL
        data["model_tag"] = asr_models.get(self.model).to_dict()
        data["asr_models"] = [m.to_dict() for m in asr_models.CATALOG]
        data["llm_presets"] = LLM_PRESETS
        return data

    @staticmethod
    def _mask(value: str) -> str:
        return ("•" * 8 + value[-4:]) if len(value or "") >= 4 else ""

    @property
    def api_key(self) -> str:
        return self._api_key

    @api_key.setter
    def api_key(self, value: str) -> None:
        self._api_key = (value or "").strip()

    @property
    def tavily_key(self) -> str:
        return self._tavily_key

    @tavily_key.setter
    def tavily_key(self, value: str) -> None:
        self._tavily_key = (value or "").strip()

    @property
    def brave_key(self) -> str:
        return self._brave_key

    @brave_key.setter
    def brave_key(self, value: str) -> None:
        self._brave_key = (value or "").strip()

    @property
    def docs_path(self) -> str:
        return (self.docs_folder or "").strip() or str(DOCS_DIR)

    @property
    def recordings_path(self) -> str:
        return (self.recordings_folder or "").strip() or str(DATA_DIR / "recordings")

    @property
    def calls_path(self) -> str:
        return (self.calls_folder or "").strip() or str(DATA_DIR / "calls")


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


def _is_local(url: str) -> bool:
    return "127.0.0.1" in (url or "") or "localhost" in (url or "")


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "si", "sì"}
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def coerce_settings(raw: dict[str, Any], base: Settings | None = None) -> Settings:
    """Applica un dizionario parziale su una base, con clamp e tipi corretti."""
    s = base or Settings()
    for f in fields(Settings):
        if f.name.startswith("_") or f.name not in raw:
            continue
        value = raw[f.name]
        current = getattr(s, f.name)
        try:
            if f.name == "input_device":
                setattr(s, f.name, None if value in (None, "", "null", -1, "-1") else int(value))
                continue
            if f.name == "system_device":
                setattr(s, f.name, None if value in (None, "", "null") else str(value))
                continue
            if isinstance(current, bool):
                value = _as_bool(value, current)
            elif isinstance(current, int) and not isinstance(current, bool):
                value = int(value)
            elif isinstance(current, float):
                value = float(value)
            else:
                value = str(value)
        except (TypeError, ValueError):
            continue
        setattr(s, f.name, value)

    # --- vincoli ---
    if s.source not in {"mic", "system", "both"}:
        s.source = "mic"
    if s.channel_mode not in {"split", "mix"}:
        s.channel_mode = "split"
    if s.vad_backend not in {"auto", "silero", "energy"}:
        s.vad_backend = "auto"
    if s.device not in {"cpu", "cuda", "auto"}:
        s.device = "cpu"
    if s.language not in {"it", "en", "auto"}:
        s.language = "it"
    if s.llm_trigger not in {"question", "every", "manual"}:
        s.llm_trigger = "question"
    if s.model not in MODEL_CHOICES:
        s.model = DEFAULT_MODEL
    if s.ui_language not in {"it", "en"}:
        s.ui_language = "it"
    if s.web_search_mode not in {"off", "fallback", "always"}:
        s.web_search_mode = "fallback"
    if s.llm_protocol not in {"openai", "anthropic"}:
        s.llm_protocol = "openai"
    s.docs_top_k = int(_clamp(s.docs_top_k, 1, 10))
    s.web_search_max_results = int(_clamp(s.web_search_max_results, 1, 8))
    s.deep_fetch_pages = int(_clamp(s.deep_fetch_pages, 1, 5))
    s.docs_folder = (s.docs_folder or "").strip()
    s.vad_threshold = _clamp(s.vad_threshold, 0.05, 0.95)
    s.end_silence_ms = int(_clamp(s.end_silence_ms, 200, 2000))
    s.min_speech_ms = int(_clamp(s.min_speech_ms, 80, 1500))
    s.max_segment_s = _clamp(s.max_segment_s, 5.0, 28.0)
    s.pre_roll_ms = int(_clamp(s.pre_roll_ms, 0, 800))
    s.cpu_threads = int(_clamp(s.cpu_threads, 1, max(1, (os.cpu_count() or 4))))
    s.beam_final = int(_clamp(s.beam_final, 1, 5))
    s.partial_interval_ms = int(_clamp(s.partial_interval_ms, 300, 3000))
    s.llm_temperature = _clamp(s.llm_temperature, 0.0, 1.5)
    s.llm_max_tokens = int(_clamp(s.llm_max_tokens, 40, 2000))
    s.llm_debounce_ms = int(_clamp(s.llm_debounce_ms, 0, 4000))
    s.llm_context_lines = int(_clamp(s.llm_context_lines, 2, 40))
    s.split_pct = int(_clamp(s.split_pct, 30, 75))
    s.font_scale = _clamp(s.font_scale, 0.8, 1.4)
    s.gain_db = _clamp(s.gain_db, -12.0, 24.0)
    s.record_segment_minutes = int(_clamp(s.record_segment_minutes, 1, 120))
    s.recordings_folder = (s.recordings_folder or "").strip()
    s.calls_folder = (s.calls_folder or "").strip()
    s.llm_base_url = (s.llm_base_url or "").strip() or "https://api.openai.com/v1"
    s.llm_model = (s.llm_model or "").strip()
    prompt = (s.llm_system_prompt or "").strip()
    if not prompt or any(prompt == legacy.strip() for legacy in LEGACY_SYSTEM_PROMPTS):
        s.llm_system_prompt = DEFAULT_SYSTEM_PROMPT
    return s


def _atomic_write(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=".tmp-", suffix=".json")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def load_settings(path: Path | None = None) -> Settings:
    cfg_path = path or CONFIG_PATH
    settings = Settings()
    if cfg_path.exists():
        try:
            raw = json.loads(cfg_path.read_text(encoding="utf-8"))
            settings = coerce_settings(raw if isinstance(raw, dict) else {}, settings)
        except (json.JSONDecodeError, OSError):
            settings = Settings()
    # override da variabile d'ambiente, comodo per test e CI
    if os.environ.get("COPILOT_API_KEY"):
        settings.api_key = os.environ["COPILOT_API_KEY"]
    if os.environ.get("TAVILY_API_KEY"):
        settings.tavily_key = os.environ["TAVILY_API_KEY"]
    if os.environ.get("BRAVE_API_KEY"):
        settings.brave_key = os.environ["BRAVE_API_KEY"]
    secrets_path = cfg_path.parent / "secrets.json"
    if secrets_path.exists():
        try:
            secret = json.loads(secrets_path.read_text(encoding="utf-8"))
            if isinstance(secret, dict):
                settings.api_key = settings.api_key or str(secret.get("llm_api_key", ""))
                settings.tavily_key = settings.tavily_key or str(secret.get("tavily_api_key", ""))
                settings.brave_key = settings.brave_key or str(secret.get("brave_api_key", ""))
        except (json.JSONDecodeError, OSError):
            pass
    return settings


def save_settings(
    settings: Settings,
    path: Path | None = None,
    clear_keys: set[str] | None = None,
) -> Settings:
    """Salva la configurazione senza mai cancellare segreti per sbaglio.

    Un processo avviato prima che una chiave esistesse (o un reset) ha il campo
    vuoto in memoria: scriverlo sopra il file cancellerebbe la chiave vera. Qui
    i valori vuoti non sovrascrivono quelli già salvati; la rimozione avviene
    solo se il nome è passato esplicitamente in ``clear_keys``.
    """
    cfg_path = path or CONFIG_PATH
    secrets_path = cfg_path.parent / "secrets.json"
    payload = {f.name: getattr(settings, f.name) for f in fields(Settings) if not f.name.startswith("_")}
    _atomic_write(cfg_path, payload)

    # non perdere le chiavi dei provider gestite dal registro
    secret: dict[str, Any] = {}
    if secrets_path.exists():
        try:
            loaded = json.loads(secrets_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                secret = loaded
        except (json.JSONDecodeError, OSError):
            secret = {}

    cleared = clear_keys or set()
    incoming = {
        "llm_api_key": settings.api_key,
        "tavily_api_key": settings.tavily_key,
        "brave_api_key": settings.brave_key,
    }
    for name, value in incoming.items():
        if name in cleared:
            secret.pop(name, None)
            continue
        value = (value or "").strip()
        if value and set(value) != {"•"}:
            secret[name] = value
        else:
            # in memoria è vuoto: recupera quello che c'è già sul disco
            stored = str(secret.get(name) or "").strip()
            if stored:
                setattr(settings, "api_key" if name == "llm_api_key" else name.removesuffix("_api_key") + "_key", stored)

    secret = {k: v for k, v in secret.items() if v or k == "provider_keys"}
    if secret or secrets_path.exists():
        _atomic_write(secrets_path, secret)
        try:
            os.chmod(secrets_path, 0o600)
        except OSError:
            pass
    return settings


def clear_api_key(settings: Settings) -> Settings:
    """Rimuove solo la chiave LLM, senza toccare Tavily e Brave."""
    settings.api_key = ""
    try:
        save_settings(settings, clear_keys={"llm_api_key"})
    except OSError:
        pass
    return settings


def defaults_dict() -> dict[str, Any]:
    return asdict(Settings())
