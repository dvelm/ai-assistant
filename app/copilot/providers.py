"""Registro di provider e modelli LLM, modificabile dall'interfaccia.

Un provider descrive *come* si parla al servizio (protocollo OpenAI o Anthropic,
base URL, header extra); un modello descrive *cosa* si chiama (id, etichetta,
reasoning, limiti). Le chiavi API non stanno qui: vivono in ``data/secrets.json``
sotto ``provider_keys``, così il registro può essere letto e mostrato senza
esporre segreti.

Nessun import da ``config`` a livello di modulo: i percorsi vengono risolti al
momento dell'uso, così i test possono puntare a una cartella temporanea.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

APP_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = APP_DIR / "data"

PROTOCOLS = {
    "openai": "OpenAI-compatibile",
    "anthropic": "Anthropic-compatibile",
}

PROVIDER_FIELDS = {
    "id",
    "label",
    "protocol",
    "base_url",
    "needs_key",
    "supports_reasoning_toggle",
    "extra_headers",
    "docs_url",
    "notes",
}
MODEL_FIELDS = {
    "id",
    "label",
    "provider",
    "reasoning",
    "max_tokens",
    "free",
    "context_length",
    "notes",
}


# --------------------------------------------------------------------- dataclass
@dataclass
class Provider:
    id: str
    label: str
    protocol: str = "openai"
    base_url: str = ""
    needs_key: bool = True
    supports_reasoning_toggle: bool = False
    extra_headers: dict[str, str] = field(default_factory=dict)
    docs_url: str = ""
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def public(self, has_key: bool, key_hint: str, models: int) -> dict[str, Any]:
        data = self.to_dict()
        data["has_key"] = has_key
        data["key_hint"] = key_hint
        data["models_count"] = models
        data["protocol_label"] = PROTOCOLS.get(self.protocol, self.protocol)
        return data


@dataclass
class ModelEntry:
    id: str
    label: str
    provider: str
    reasoning: str = "auto"  # auto | off | on
    max_tokens: int = 0  # 0 -> usa llm_max_tokens delle impostazioni
    free: bool = False
    context_length: int = 0
    notes: str = ""

    @property
    def key(self) -> str:
        return f"{self.provider}/{self.id}"

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["key"] = self.key
        return data


DEFAULT_PROVIDERS: list[dict[str, Any]] = [
    {
        "id": "kilo",
        "label": "Kilo Gateway",
        "protocol": "openai",
        "base_url": "https://ai-gateway.kilo.ai/api/v1",
        "needs_key": True,
        "supports_reasoning_toggle": True,
        "docs_url": "https://kilo.ai/docs/gateway/api-reference",
        "notes": "Un'unica chiave per centinaia di modelli. I modelli :free non addebitano credito.",
    },
    {
        "id": "openai",
        "label": "OpenAI",
        "protocol": "openai",
        "base_url": "https://api.openai.com/v1",
        "needs_key": True,
        "docs_url": "https://platform.openai.com/docs/api-reference",
    },
    {
        "id": "groq",
        "label": "Groq (veloce)",
        "protocol": "openai",
        "base_url": "https://api.groq.com/openai/v1",
        "needs_key": True,
        "docs_url": "https://console.groq.com/docs/openai",
    },
    {
        "id": "openrouter",
        "label": "OpenRouter",
        "protocol": "openai",
        "base_url": "https://openrouter.ai/api/v1",
        "needs_key": True,
        "docs_url": "https://openrouter.ai/docs/api-reference",
    },
    {
        "id": "anthropic",
        "label": "Anthropic",
        "protocol": "anthropic",
        "base_url": "https://api.anthropic.com",
        "needs_key": True,
        "docs_url": "https://docs.anthropic.com/en/api/messages",
    },
    {
        "id": "ollama",
        "label": "Ollama (locale)",
        "protocol": "openai",
        "base_url": "http://127.0.0.1:11434/v1",
        "needs_key": False,
        "docs_url": "https://github.com/ollama/ollama/blob/main/docs/openai.md",
    },
    {
        "id": "lmstudio",
        "label": "LM Studio (locale)",
        "protocol": "openai",
        "base_url": "http://127.0.0.1:1234/v1",
        "needs_key": False,
    },
    {
        "id": "llamacpp",
        "label": "llama.cpp server (locale)",
        "protocol": "openai",
        "base_url": "http://127.0.0.1:8080/v1",
        "needs_key": False,
    },
]

DEFAULT_MODELS: list[dict[str, Any]] = [
    {
        "id": "nvidia/nemotron-3.5-super-vl:free",
        "label": "NVIDIA Nemotron 3.5 Super VL (free)",
        "provider": "kilo",
        "reasoning": "off",
        "free": True,
        "context_length": 1000000,
        "notes": "Multimodale MoE 120B (12B attivi). Con reasoning disattivato risponde in ~1,3 s.",
    },
    {
        "id": "nvidia/nemotron-3.5-super-vl",
        "label": "NVIDIA Nemotron 3.5 Super VL",
        "provider": "kilo",
        "reasoning": "auto",
        "context_length": 1048576,
    },
    {"id": "gpt-6.1-terra", "label": "GPT-6.1 Terra", "provider": "openai"},
    {"id": "llama-3.3-70b-versatile", "label": "Llama 3.3 70B", "provider": "groq"},
    {"id": "openai/gpt-4o-mini", "label": "GPT-4o mini", "provider": "openrouter"},
    {"id": "claude-sonnet-4-5", "label": "Claude Sonnet 4.5", "provider": "anthropic"},
    {"id": "llama3.1", "label": "llama3.1 (8B)", "provider": "ollama"},
    {"id": "local-model", "label": "Modello locale", "provider": "lmstudio"},
    {"id": "local-model", "label": "Modello locale", "provider": "llamacpp"},
]

DEFAULT_ACTIVE = "kilo/nvidia/nemotron-3.5-super-vl:free"


@dataclass
class Registry:
    providers: list[Provider] = field(default_factory=list)
    models: list[ModelEntry] = field(default_factory=list)
    active_model: str = DEFAULT_ACTIVE

    # ------------------------------------------------------------------ lookup
    def provider(self, provider_id: str) -> Provider | None:
        return next((p for p in self.providers if p.id == provider_id), None)

    def model(self, key: str) -> ModelEntry | None:
        return next((m for m in self.models if m.key == key), None)

    def models_of(self, provider_id: str) -> list[ModelEntry]:
        return [m for m in self.models if m.provider == provider_id]

    def active(self) -> ModelEntry | None:
        entry = self.model(self.active_model)
        if entry:
            return entry
        return self.models[0] if self.models else None

    def active_provider(self) -> Provider | None:
        entry = self.active()
        return self.provider(entry.provider) if entry else None

    # ------------------------------------------------------------------ mutate
    def upsert_provider(self, data: dict[str, Any]) -> Provider:
        label = str(data.get("label") or "").strip()
        pid = slug(str(data.get("id") or label))
        if not pid or not label:
            raise ValueError("servono almeno nome e identificativo del provider")
        protocol = str(data.get("protocol") or "openai")
        if protocol not in PROTOCOLS:
            raise ValueError(f"protocollo non supportato: {protocol}")
        base_url = str(data.get("base_url") or "").strip().rstrip("/")
        if not base_url:
            raise ValueError("base URL mancante")
        headers = data.get("extra_headers") or {}
        if not isinstance(headers, dict):
            raise ValueError("extra_headers deve essere un oggetto JSON")
        provider = Provider(
            id=pid,
            label=label,
            protocol=protocol,
            base_url=base_url,
            needs_key=_as_bool(data.get("needs_key"), True),
            supports_reasoning_toggle=_as_bool(data.get("supports_reasoning_toggle"), False),
            extra_headers={str(k): str(v) for k, v in headers.items() if str(k).strip()},
            docs_url=str(data.get("docs_url") or "").strip(),
            notes=str(data.get("notes") or "").strip()[:400],
        )
        existing = self.provider(pid)
        if existing:
            self.providers[self.providers.index(existing)] = provider
        else:
            self.providers.append(provider)
        return provider

    def delete_provider(self, provider_id: str) -> bool:
        provider = self.provider(provider_id)
        if not provider:
            return False
        self.providers.remove(provider)
        self.models = [m for m in self.models if m.provider != provider_id]
        if self.active() is None:
            raise ValueError("non puoi eliminare l'ultimo provider con modelli")
        if self.model(self.active_model) is None:
            self.active_model = self.models[0].key
        return True

    def upsert_model(self, data: dict[str, Any]) -> ModelEntry:
        model_id = str(data.get("id") or "").strip()
        provider_id = str(data.get("provider") or "").strip()
        if not model_id:
            raise ValueError("id del modello mancante")
        if not self.provider(provider_id):
            raise ValueError(f"provider sconosciuto: {provider_id}")
        reasoning = str(data.get("reasoning") or "auto")
        if reasoning not in {"auto", "off", "on"}:
            reasoning = "auto"
        entry = ModelEntry(
            id=model_id,
            label=str(data.get("label") or model_id).strip(),
            provider=provider_id,
            reasoning=reasoning,
            max_tokens=max(0, int(data.get("max_tokens") or 0)),
            free=_as_bool(data.get("free"), False),
            context_length=max(0, int(data.get("context_length") or 0)),
            notes=str(data.get("notes") or "").strip()[:400],
        )
        existing = self.model(entry.key)
        if existing:
            self.models[self.models.index(existing)] = entry
        else:
            self.models.append(entry)
        return entry

    def delete_model(self, key: str) -> bool:
        entry = self.model(key)
        if not entry:
            return False
        if len(self.models) <= 1:
            raise ValueError("non puoi eliminare l'ultimo modello")
        self.models.remove(entry)
        if self.active_model == key:
            self.active_model = self.models[0].key
        return True

    def set_active(self, key: str) -> bool:
        if not self.model(key):
            raise ValueError(f"modello sconosciuto: {key}")
        self.active_model = key
        return True

    # ------------------------------------------------------------------ payloads
    def public(self, keys: dict[str, str]) -> dict[str, Any]:
        out = []
        for provider in self.providers:
            key = keys.get(provider.id, "")
            out.append(
                provider.public(
                    has_key=bool(key),
                    key_hint=mask(key),
                    models=len(self.models_of(provider.id)),
                )
            )
        active = self.active()
        return {
            "providers": out,
            "models": [m.to_dict() for m in self.models],
            "active_model": active.key if active else "",
            "active": active.to_dict() if active else None,
            "protocols": [{"id": k, "label": v} for k, v in PROTOCOLS.items()],
            "defaults": {"active_model": DEFAULT_ACTIVE},
        }


# --------------------------------------------------------------------- helpers
def mask(value: str) -> str:
    value = (value or "").strip()
    return ("•" * 8 + value[-4:]) if len(value) >= 4 else ""


def slug(value: str) -> str:
    text = re.sub(r"[^a-z0-9]+", "-", (value or "").lower()).strip("-")
    return text[:40]


def _as_bool(value: Any, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "yes", "on", "si", "sì"}
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def _paths() -> tuple[Path, Path]:
    """Percorsi correnti di registro e segreti (seguono ``config.CONFIG_PATH``)."""
    try:
        from .config import CONFIG_PATH  # import locale: evita il ciclo
    except Exception:  # pragma: no cover - difesa
        return DATA_DIR / "providers.json", DATA_DIR / "secrets.json"
    base = Path(CONFIG_PATH).parent
    return base / "providers.json", base / "secrets.json"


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


def default_registry() -> Registry:
    """Registro di fabbrica, usato al primo avvio e dal ripristino."""
    return Registry(
        providers=[Provider(**p) for p in DEFAULT_PROVIDERS],
        models=[ModelEntry(**m) for m in DEFAULT_MODELS],
        active_model=DEFAULT_ACTIVE,
    )


def load_registry(providers_path: Path | None = None) -> Registry:
    path = providers_path or _paths()[0]
    if not path.exists():
        return default_registry()
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default_registry()
    if not isinstance(raw, dict):
        return default_registry()
    registry = default_registry()
    try:
        if isinstance(raw.get("providers"), list):
            registry.providers = [
                Provider(**{k: v for k, v in row.items() if k in PROVIDER_FIELDS})
                for row in raw["providers"]
                if isinstance(row, dict) and row.get("id")
            ]
        if isinstance(raw.get("models"), list):
            registry.models = [
                ModelEntry(**{k: v for k, v in row.items() if k in MODEL_FIELDS})
                for row in raw["models"]
                if isinstance(row, dict) and row.get("id") and row.get("provider")
            ]
        registry.active_model = str(raw.get("active_model") or "")
    except TypeError:
        return default_registry()
    if not registry.providers or not registry.models:
        return default_registry()
    if not registry.model(registry.active_model):
        registry.active_model = registry.models[0].key
    return registry


def save_registry(registry: Registry, providers_path: Path | None = None) -> None:
    path = providers_path or _paths()[0]
    payload = {
        "version": 1,
        "active_model": registry.active_model,
        "providers": [p.to_dict() for p in registry.providers],
        "models": [
            {k: v for k, v in m.to_dict().items() if k != "key"} for m in registry.models
        ],
    }
    _atomic_write(path, payload)


def load_keys(secrets_path: Path | None = None) -> dict[str, str]:
    path = secrets_path or _paths()[1]
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return {}
    keys = raw.get("provider_keys") if isinstance(raw, dict) else None
    if not isinstance(keys, dict):
        return {}
    return {str(k): str(v) for k, v in keys.items() if v}


def save_key(provider_id: str, key: str, secrets_path: Path | None = None) -> None:
    """Scrive solo la chiave del provider, preservando gli altri segreti."""
    path = secrets_path or _paths()[1]
    try:
        raw = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    except (json.JSONDecodeError, OSError):
        raw = {}
    if not isinstance(raw, dict):
        raw = {}
    keys = raw.get("provider_keys")
    if not isinstance(keys, dict):
        keys = {}
    key = (key or "").strip()
    if key:
        keys[provider_id] = key
    else:
        keys.pop(provider_id, None)
    raw["provider_keys"] = keys
    entry = keys.get(provider_id)
    if entry:
        raw["llm_api_key"] = entry
    elif raw.get("llm_api_key"):
        raw.pop("llm_api_key", None)
    _atomic_write(path, raw)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def resolve(registry: Registry, keys: dict[str, str]) -> tuple[Provider | None, ModelEntry | None, str]:
    entry = registry.active()
    provider = registry.provider(entry.provider) if entry else None
    key = keys.get(provider.id, "") if provider else ""
    return provider, entry, key
