"""Catalogo dei modelli di trascrizione: un solo posto per id, peso, tag e consiglio.

Ogni modello dichiara il motore (faster-whisper o Cohere/transformers), la dimensione
del download e il tag di prestazioni mostrato in interfaccia. Il modello consigliato
(``recommended``) è anche il default dell'app.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# id -> modello whisper (faster-whisper) o repo Hugging Face
ENGINE_WHISPER = "whisper"
ENGINE_COHERE = "cohere"


@dataclass(frozen=True)
class AsrModel:
    id: str
    label: str
    engine: str
    repo: str
    size_mb: int
    speed: str  # very-fast | fast | medium | slow
    quality: str  # high | medium | basic | low
    rt_factor: str  # moltiplicatore rispetto al tempo reale, misurato su questa CPU
    note_it: str
    note_en: str
    recommended: bool = False
    hotwords: bool = True

    @property
    def needs(self) -> str:
        """Pacchetto extra richiesto dal motore (vuoto per faster-whisper)."""
        return "transformers>=5.27" if self.engine == ENGINE_COHERE else ""

    def to_dict(self, downloaded: bool = False) -> dict:
        return {
            "id": self.id,
            "label": self.label,
            "engine": self.engine,
            "size_mb": self.size_mb,
            "speed": self.speed,
            "quality": self.quality,
            "rt_factor": self.rt_factor,
            "note_it": self.note_it,
            "note_en": self.note_en,
            "recommended": self.recommended,
            "hotwords": self.hotwords,
            "needs": self.needs,
            "downloaded": downloaded,
        }


# Ordine = ordine in interfaccia. Il primo consigliato è il default.
CATALOG: tuple[AsrModel, ...] = (
    AsrModel(
        id="cohere-nano",
        label="Cohere Transcribe 2 Nano",
        engine=ENGINE_COHERE,
        repo="CohereLabs/cohere-transcribe-2.0-nano",
        size_mb=910,
        speed="very-fast",
        quality="high",
        rt_factor="13×",
        note_it="0,9 GB · 13× tempo reale (0,2–0,8 s per turno) · qualità alta · senza hotword",
        note_en="0.9 GB · 13× real time (0.2–0.8 s per turn) · high quality · no hotwords",
        recommended=True,
        hotwords=False,
    ),
    AsrModel(
        id="cohere-2b",
        label="Cohere Transcribe 2 (2B)",
        engine=ENGINE_COHERE,
        repo="CohereLabs/cohere-transcribe-2.0",
        size_mb=4300,
        speed="medium",
        quality="high",
        rt_factor="2,8×",
        note_it="4,3 GB · 2,8× tempo reale (1–3,5 s per turno) · ~4,6 GB di RAM · qualità massima sul parlato difficile",
        note_en="4.3 GB · 2.8× real time (1–3.5 s per turn) · ~4.6 GB RAM · best quality on hard audio",
        hotwords=False,
    ),
    AsrModel(
        id="small",
        label="Whisper small",
        engine=ENGINE_WHISPER,
        repo="small",
        size_mb=484,
        speed="fast",
        quality="medium",
        rt_factor="2,7×",
        note_it="0,5 GB · 2,7× tempo reale · qualità media · accetta hotword",
        note_en="0.5 GB · 2.7× real time · medium quality · supports hotwords",
    ),
    AsrModel(
        id="base",
        label="Whisper base",
        engine=ENGINE_WHISPER,
        repo="base",
        size_mb=145,
        speed="very-fast",
        quality="basic",
        rt_factor="7×",
        note_it="0,15 GB · 7× tempo reale · qualità base · accetta hotword",
        note_en="0.15 GB · 7× real time · basic quality · supports hotwords",
    ),
    AsrModel(
        id="tiny",
        label="Whisper tiny",
        engine=ENGINE_WHISPER,
        repo="tiny",
        size_mb=75,
        speed="very-fast",
        quality="low",
        rt_factor="11×",
        note_it="75 MB · 11× tempo reale · qualità bassa · solo per prove",
        note_en="75 MB · 11× real-time · low quality · for quick tests only",
    ),
    AsrModel(
        id="medium",
        label="Whisper medium",
        engine=ENGINE_WHISPER,
        repo="medium",
        size_mb=1530,
        speed="slow",
        quality="high",
        rt_factor="1×",
        note_it="1,5 GB · ~1× tempo reale · qualità alta · accetta hotword",
        note_en="1.5 GB · ~1× real time · high quality · supports hotwords",
    ),
    AsrModel(
        id="large-v3-turbo",
        label="Whisper large-v3 turbo",
        engine=ENGINE_WHISPER,
        repo="large-v3-turbo",
        size_mb=1620,
        speed="slow",
        quality="high",
        rt_factor="0,7×",
        note_it="1,6 GB · ~0,7× tempo reale · qualità alta · troppo lento per il live",
        note_en="1.6 GB · ~0.7× real time · high quality · too slow for live",
    ),
)

BY_ID: dict[str, AsrModel] = {m.id: m for m in CATALOG}
MODEL_IDS: tuple[str, ...] = tuple(m.id for m in CATALOG)
DEFAULT_MODEL_ID: str = next(m.id for m in CATALOG if m.recommended)


def get(model_id: str | None) -> AsrModel:
    return BY_ID.get(str(model_id or "").strip(), BY_ID[DEFAULT_MODEL_ID])


def is_valid(model_id: str) -> bool:
    return str(model_id or "") in BY_ID


def whisper_alias(model_id: str) -> str:
    """Nome accettato da faster-whisper per un id del catalogo."""
    model = get(model_id)
    return model.repo if model.engine == ENGINE_WHISPER else ""


def models_dir_for(models_dir: Path | str | None) -> Path:
    return Path(models_dir) if models_dir else Path.cwd() / "models"


def is_downloaded(model_id: str, models_dir: Path | str | None = None) -> bool:
    """Vero se i pesi sono già in cache locale (nessun download al primo uso)."""
    model = get(model_id)
    if model.engine == ENGINE_WHISPER:
        root = models_dir_for(models_dir)
        direct = root / model.repo / "model.bin"
        if direct.exists():
            return True
        # l'organizzazione del repo varia (Systran, mobiuslabsgmbh, ...)
        for repo_dir in root.glob(f"models--*faster-whisper-{model.repo}"):
            if any(repo_dir.glob("snapshots/*/model.bin")):
                return True
        return False
    # Cohere: cache Hugging Face (HF_HOME se impostata)
    import os

    hf_home = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    slug = "models--" + model.repo.replace("/", "--")
    root = hf_home / "hub" / slug / "snapshots"
    if not root.exists():
        return False
    return any((snap / "model.safetensors").exists() for snap in root.iterdir() if snap.is_dir())
