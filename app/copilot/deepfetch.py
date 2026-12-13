"""Estrazione del testo delle pagine web, usata per verificare una risposta.

La ricerca web restituisce solo titolo e frammento: abbastanza per una prima
risposta veloce, non per confermarla. Questo modulo scarica le pagine candidate
e ne estrae il testo leggibile, senza browser e senza dipendenze nuove.

Non è un crawler: poche URL per volta, timeout breve, testo tagliato. Se una
pagina è protetta o non è HTML, l'errore viene restituito e la verifica continua
con le altre.
"""

from __future__ import annotations

import asyncio
import html
import io
import logging
import re
import time
from dataclasses import dataclass, field

import httpx

log = logging.getLogger(__name__)

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

_BLOCK_TAGS = (
    "p|div|section|article|main|li|h1|h2|h3|h4|h5|h6|tr|br|blockquote|pre|td"
)
_DROP_BLOCKS = re.compile(
    r"(?is)<(script|style|noscript|svg|iframe|form|nav|footer|header|aside|button)[^>]*>.*?</\1>"
)
_TITLE = re.compile(r"(?is)<title[^>]*>(.*?)</title>")
_MAIN = re.compile(r"(?is)<(article|main)\b[^>]*>(.*?)</\1>")
_PARAGRAPH = re.compile(r"(?is)<p\b[^>]*>(.*?)</p>")
_META_DESC = re.compile(
    r'(?is)<meta[^>]+(?:name|property)=["\'](?:description|og:description)["\'][^>]+content=["\'](.*?)["\']'
)


@dataclass
class FetchedPage:
    url: str
    title: str = ""
    text: str = ""
    chars: int = 0
    elapsed_ms: int = 0
    error: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.text) and not self.error


@dataclass
class FetchOutcome:
    pages: list[FetchedPage] = field(default_factory=list)
    elapsed_ms: int = 0

    @property
    def usable(self) -> list[FetchedPage]:
        return [p for p in self.pages if p.ok]


def _clean_text(raw: str) -> str:
    text = re.sub(r"(?is)<[^>]+>", "\n", raw)
    text = html.unescape(text)
    text = re.sub(r"[ \t\r\f\v]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text)
    return text.strip()


def extract_pdf(data: bytes, limit: int = 4000, max_pages: int = 12) -> tuple[str, str]:
    """Estrae titolo e testo da un PDF (serve ``pypdf``)."""
    if not data:
        return "", ""
    try:
        from pypdf import PdfReader
    except ImportError as exc:  # pragma: no cover - dipende dall'ambiente
        raise RuntimeError("pypdf non installato") from exc
    reader = PdfReader(io.BytesIO(data))
    title = ""
    try:
        meta_title = reader.metadata.title if reader.metadata else None
        title = str(meta_title).strip()[:160] if meta_title else ""
    except Exception:  # noqa: BLE001 - metadati sporchi non devono fermare l'estrazione
        title = ""
    parts: list[str] = []
    for page in reader.pages[:max_pages]:
        text = (page.extract_text() or "").strip()
        if len(text) >= 40:
            parts.append(re.sub(r"[ \t]+", " ", text))
    text = re.sub(r"\n{3,}", "\n\n", "\n\n".join(parts)).strip()
    return title, text[:limit]


def extract_text(markup: str, limit: int = 4000) -> tuple[str, str]:
    """Estrae titolo e testo da una pagina HTML, con euristica da articolo."""
    if not markup:
        return "", ""
    title_match = _TITLE.search(markup)
    title = _clean_text(title_match.group(1)) if title_match else ""
    body = _DROP_BLOCKS.sub(" ", markup)

    main_match = _MAIN.search(body)
    main = main_match.group(2) if main_match else ""

    paragraphs = [
        _clean_text(p)
        for p in _PARAGRAPH.findall(main or body)
    ]
    paragraphs = [p for p in paragraphs if len(p) >= 55]
    text = "\n\n".join(paragraphs)
    if len(text) < 320:
        fallback = _clean_text(re.sub(rf"(?i)</?(?:{_BLOCK_TAGS})\b[^>]*>", "\n", main or body))
        if len(fallback) > len(text):
            text = fallback
    if len(text) < 80:
        desc = _META_DESC.search(markup)
        if desc:
            text = _clean_text(desc.group(1))
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return title[:160], text[:limit]


class DeepFetch:
    """Scarica e pulisce le pagine, in parallelo ma con un tetto."""

    def __init__(
        self,
        timeout: float = 7.0,
        max_chars: int = 4000,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.timeout = timeout
        self.max_chars = max_chars
        self.transport = transport

    async def fetch(self, urls: list[str], limit: int = 3) -> FetchOutcome:
        started = time.perf_counter()
        targets = [u for u in dict.fromkeys(urls) if str(u).startswith("http")][: max(1, limit)]
        outcome = FetchOutcome()
        if not targets:
            outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
            return outcome

        semaphore = asyncio.Semaphore(3)

        async def _one(url: str) -> FetchedPage:
            async with semaphore:
                return await self._fetch_one(url)

        outcome.pages = await asyncio.gather(*(_one(u) for u in targets))
        outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
        return outcome

    async def _fetch_one(self, url: str) -> FetchedPage:
        t0 = time.perf_counter()
        page = FetchedPage(url=url)
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(connect=5.0, read=self.timeout, write=5.0, pool=5.0),
                follow_redirects=True,
                transport=self.transport,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "it-IT,it;q=0.9,en;q=0.8"},
            ) as client:
                resp = await client.get(url)
            page.elapsed_ms = int((time.perf_counter() - t0) * 1000)
            if resp.status_code >= 400:
                page.error = f"HTTP {resp.status_code}"
                return page
            content_type = resp.headers.get("content-type", "").lower()
            if "pdf" in content_type or url.split("?", 1)[0].lower().endswith(".pdf"):
                title, text = await asyncio.to_thread(extract_pdf, resp.content, self.max_chars)
                page.title = title
                page.text = text
                page.chars = len(text)
                if not text:
                    page.error = "PDF senza testo estraibile (forse scansionato)"
                return page
            if "html" not in content_type and "xml" not in content_type and content_type:
                page.error = f"contenuto non HTML ({content_type.split(';')[0]})"
                return page
            title, text = extract_text(resp.text, self.max_chars)
            page.title = title
            page.text = text
            page.chars = len(text)
            if not text:
                page.error = "nessun testo estraibile"
        except httpx.HTTPError as exc:
            page.error = type(exc).__name__
        except Exception as exc:  # noqa: BLE001
            log.warning("deep fetch fallita su %s: %s", url, exc)
            page.error = str(exc)[:160]
        page.elapsed_ms = int((time.perf_counter() - t0) * 1000)
        return page
