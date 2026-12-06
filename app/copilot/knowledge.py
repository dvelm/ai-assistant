"""Documentazione locale: indicizzazione e ricerca lessicale (BM25).

I file stanno in una cartella (default ``app/docs``) e vengono letti **solo in
locale**: nessun contenuto viene caricato da remoto. Formati: ``.md``, ``.txt``,
``.html``/``.htm``, ``.pdf`` (serve ``pypdf``, già presente).

La ricerca è volutamente senza embedding: zero API, zero costi, e su documenti
aziendali (poche centinaia di pagine) la copertura lessicale è più che sufficiente
per scegliere i 3–5 passaggi da mettere nel prompt.
"""

from __future__ import annotations

import html
import logging
import math
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock

log = logging.getLogger(__name__)

SUPPORTED = {".md", ".markdown", ".txt", ".rst", ".html", ".htm", ".pdf"}
MAX_CHUNK_CHARS = 1000
MIN_CHUNK_CHARS = 80

STOPWORDS = set(
    """il lo la i gli le un uno una di a da in con su per tra fra che chi cui non
    piu molto anche come dove quando cosa e ed o ma se del della dei delle al alla
    ai alle dal dalla nel nella sul sulla sono essere stato stata stati state ha
    hanno ho hai avete abbiamo mi ti ci si vi ne questo questa questi queste quello
    quella quelli quelle the a an and or of to in on for with is are was were be
    been this that these those it its as at by from""".split()
)


def _strip_accents(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", text) if unicodedata.category(c) != "Mn")


def tokenize(text: str) -> list[str]:
    text = _strip_accents((text or "").lower())
    words = re.findall(r"[a-z0-9][a-z0-9._-]{1,}", text)
    return [w for w in words if w not in STOPWORDS and len(w) > 2]


def _clean_html(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?s)<[^>]+>", " ", raw)
    return html.unescape(re.sub(r"[ \t]+", " ", raw))


@dataclass
class Chunk:
    doc_id: str
    title: str
    text: str
    path: str
    page: int | None = None
    score: float = 0.0
    coverage: float = 0.0

    def to_source(self) -> dict:
        return {"kind": "doc", "title": self.title, "path": self.path, "page": self.page}


@dataclass
class KnowledgeStats:
    folder: str
    files: int = 0
    chunks: int = 0
    chars: int = 0
    files_detail: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "folder": self.folder,
            "files": self.files,
            "chunks": self.chunks,
            "chars": self.chars,
            "files_detail": self.files_detail[:60],
            "errors": self.errors[:10],
        }


class KnowledgeBase:
    def __init__(self, folder: str | Path) -> None:
        self.folder = Path(folder)
        self._lock = Lock()
        self._chunks: list[Chunk] = []
        self._tokens: list[list[str]] = []
        self._df: dict[str, int] = {}
        self._avgdl: float = 0.0
        self._stats = KnowledgeStats(folder=str(self.folder))
        self._indexed = False

    # ------------------------------------------------------------------ indexing
    def reindex(self) -> KnowledgeStats:
        """Forza la rilettura della cartella (dopo aver aggiunto o cambiato file)."""
        with self._lock:
            self._indexed = False
        return self.index()

    def ensure_indexed(self) -> None:
        with self._lock:
            if self._indexed:
                return
        self.index()

    def index(self) -> KnowledgeStats:
        chunks: list[Chunk] = []
        stats = KnowledgeStats(folder=str(self.folder))
        files_detail: list[dict] = []
        errors: list[str] = []

        if not self.folder.exists():
            stats.errors.append(f"cartella non trovata: {self.folder}")
        else:
            for path in sorted(self.folder.rglob("*")):
                if not path.is_file() or path.suffix.lower() not in SUPPORTED:
                    continue
                if any(part.startswith(".") for part in path.parts) or path.name.startswith("~$"):
                    continue
                try:
                    doc_chunks = self._load_file(path)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{path.name}: {exc}")
                    continue
                if not doc_chunks:
                    continue
                chunks.extend(doc_chunks)
                size = sum(len(c.text) for c in doc_chunks)
                stats.chars += size
                files_detail.append({"name": path.name, "chunks": len(doc_chunks), "chars": size})

        tokens = [tokenize(f"{c.title} {c.text}") for c in chunks]
        df: dict[str, int] = {}
        for toks in tokens:
            for term in set(toks):
                df[term] = df.get(term, 0) + 1
        avgdl = (sum(len(t) for t in tokens) / len(tokens)) if tokens else 0.0

        with self._lock:
            self._chunks = chunks
            self._tokens = tokens
            self._df = df
            self._avgdl = avgdl
            self._indexed = True
            stats.files = len(files_detail)
            stats.chunks = len(chunks)
            stats.files_detail = files_detail
            stats.errors = errors
            self._stats = stats
        log.info("documentazione indicizzata: %s file, %s chunk da %s", stats.files, stats.chunks, self.folder)
        return stats

    def _load_file(self, path: Path) -> list[Chunk]:
        suffix = path.suffix.lower()
        if suffix == ".pdf":
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            out: list[Chunk] = []
            for number, page in enumerate(reader.pages, start=1):
                text = (page.extract_text() or "").strip()
                if len(text) < MIN_CHUNK_CHARS:
                    continue
                for piece in self._split(text):
                    out.append(
                        Chunk(
                            doc_id=f"{path.name}",
                            title=f"{path.stem} (p. {number})",
                            text=piece,
                            path=str(path),
                            page=number,
                        )
                    )
            return out

        raw = path.read_text(encoding="utf-8", errors="replace")
        if suffix in {".html", ".htm"}:
            raw = _clean_html(raw)
        return [
            Chunk(doc_id=path.name, title=self._title(path, raw), text=piece, path=str(path))
            for piece in self._split(raw)
        ]

    @staticmethod
    def _title(path: Path, raw: str) -> str:
        for line in raw.splitlines()[:40]:
            stripped = line.strip()
            if stripped.startswith("#"):
                return stripped.lstrip("#").strip()[:100]
        return path.stem.replace("-", " ").replace("_", " ").strip()[:100]

    @staticmethod
    def _split(text: str) -> list[str]:
        text = re.sub(r"\r\n?", "\n", text).strip()
        if not text:
            return []
        paragraphs = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
        chunks: list[str] = []
        current = ""
        for paragraph in paragraphs:
            if len(paragraph) > MAX_CHUNK_CHARS:
                if current:
                    chunks.append(current)
                    current = ""
                for i in range(0, len(paragraph), MAX_CHUNK_CHARS):
                    chunks.append(paragraph[i : i + MAX_CHUNK_CHARS])
                continue
            if len(current) + len(paragraph) + 2 > MAX_CHUNK_CHARS and current:
                chunks.append(current)
                current = paragraph
            else:
                current = f"{current}\n\n{paragraph}".strip() if current else paragraph
        if current:
            chunks.append(current)
        return [c for c in chunks if len(c) >= MIN_CHUNK_CHARS]

    # ------------------------------------------------------------------ search
    def search(self, query: str, k: int = 4) -> list[Chunk]:
        self.ensure_indexed()
        terms = tokenize(query)
        if not terms:
            return []
        with self._lock:
            chunks = self._chunks
            tokens = self._tokens
            df = dict(self._df)
            avgdl = self._avgdl
        if not chunks:
            return []

        n = len(chunks)
        idf = {t: math.log(1 + (n - df.get(t, 0) + 0.5) / (df.get(t, 0) + 0.5)) for t in set(terms)}
        k1, b = 1.4, 0.75
        scored: list[Chunk] = []
        for chunk, toks, in zip(chunks, tokens):
            if not toks:
                continue
            tf: dict[str, int] = {}
            for term in toks:
                tf[term] = tf.get(term, 0) + 1
            dl = len(toks)
            score = 0.0
            matched = 0
            for term in set(terms):
                freq = tf.get(term, 0)
                if freq:
                    matched += 1
                    score += idf[term] * (freq * (k1 + 1)) / (freq + k1 * (1 - b + b * dl / max(avgdl, 1)))
            title_terms = set(tokenize(chunk.title))
            score += 0.9 * len(title_terms & set(terms))
            if score > 0:
                coverage = matched / len(set(terms))
                scored.append(
                    Chunk(
                        doc_id=chunk.doc_id,
                        title=chunk.title,
                        text=chunk.text,
                        path=chunk.path,
                        page=chunk.page,
                        score=round(score, 3),
                        coverage=round(coverage, 2),
                    )
                )
        scored.sort(key=lambda c: (c.score, c.coverage), reverse=True)
        return scored[: max(1, k)]

    def stats(self) -> KnowledgeStats:
        self.ensure_indexed()
        with self._lock:
            return KnowledgeStats(**self._stats.to_dict())
