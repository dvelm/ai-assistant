"""Ricerca web con fallback: Tavily prima, Brave se Tavily fallisce o è vuoto.

Le due API rispondono in modo diverso, quindi il risultato viene normalizzato in
``WebResult``. Nessuna chiave hardcoded: arrivano da ``Settings`` (env o
``data/secrets.json``). Se nessuna chiave è configurata la funzione restituisce
un esito vuoto con l'errore leggibile, non un crash.
"""

from __future__ import annotations

import html
import logging
import re
import time
from dataclasses import dataclass, field

import httpx

log = logging.getLogger(__name__)

TAVILY_URL = "https://api.tavily.com/search"
BRAVE_URL = "https://api.search.brave.com/res/v1/web/search"


def _clean(text: str, limit: int = 320) -> str:
    text = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", text or "")
    text = re.sub(r"(?s)<[^>]+>", " ", text)
    text = html.unescape(re.sub(r"\s+", " ", text)).strip()
    return text[:limit]


@dataclass
class WebResult:
    title: str
    url: str
    snippet: str
    provider: str

    def to_source(self) -> dict:
        return {"kind": "web", "title": self.title, "url": self.url, "provider": self.provider}


@dataclass
class WebOutcome:
    results: list[WebResult] = field(default_factory=list)
    provider: str = ""
    errors: list[str] = field(default_factory=list)
    elapsed_ms: int = 0


class WebSearch:
    def __init__(
        self,
        tavily_key: str = "",
        brave_key: str = "",
        timeout: float = 8.0,
        transport: httpx.AsyncBaseTransport | None = None,
        depth: str = "fast",
    ) -> None:
        self.tavily_key = (tavily_key or "").strip()
        self.brave_key = (brave_key or "").strip()
        self.timeout = timeout
        self.transport = transport
        # "fast" taglia la latenza: la bozza deve arrivare subito, il testo
        # completo delle pagine lo scarica poi DeepFetch.
        self.depth = depth if depth in {"basic", "advanced", "fast", "ultra-fast"} else "fast"

    @property
    def configured(self) -> bool:
        return bool(self.tavily_key or self.brave_key)

    async def search(self, query: str, max_results: int = 4) -> WebOutcome:
        started = time.perf_counter()
        query = (query or "").strip()[:400]
        outcome = WebOutcome()
        if not query:
            outcome.errors.append("query vuota")
            return outcome
        if not self.configured:
            outcome.errors.append("nessuna chiave Tavily/Brave configurata")
            return outcome

        if self.tavily_key:
            try:
                results = await self._tavily(query, max_results)
                if results:
                    outcome.results = results
                    outcome.provider = "tavily"
                    outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
                    return outcome
                outcome.errors.append("tavily: nessun risultato")
            except Exception as exc:  # noqa: BLE001
                outcome.errors.append(f"tavily: {exc}")
                log.warning("Tavily fallita: %s", exc)

        if self.brave_key:
            try:
                results = await self._brave(query, max_results)
                if results:
                    outcome.results = results
                    outcome.provider = "brave"
                    outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
                    return outcome
                outcome.errors.append("brave: nessun risultato")
            except Exception as exc:  # noqa: BLE001
                outcome.errors.append(f"brave: {exc}")
                log.warning("Brave fallita: %s", exc)

        outcome.elapsed_ms = int((time.perf_counter() - started) * 1000)
        return outcome

    async def _tavily(self, query: str, max_results: int) -> list[WebResult]:
        payload = {
            "api_key": self.tavily_key,
            "query": query,
            "max_results": max(1, min(20, max_results)),
            "search_depth": self.depth,
            "include_answer": False,
            "include_raw_content": False,
        }
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            resp = await client.post(TAVILY_URL, json=payload)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        out: list[WebResult] = []
        for row in data.get("results") or []:
            url = (row.get("url") or "").strip()
            if not url:
                continue
            out.append(
                WebResult(
                    title=_clean(row.get("title") or url, 140),
                    url=url,
                    snippet=_clean(row.get("content") or ""),
                    provider="tavily",
                )
            )
        return out[:max_results]

    async def _brave(self, query: str, max_results: int) -> list[WebResult]:
        headers = {
            "Accept": "application/json",
            "X-Subscription-Token": self.brave_key,
        }
        params = {"q": query, "count": max(1, min(20, max_results)), "safesearch": "moderate"}
        async with httpx.AsyncClient(timeout=self.timeout, transport=self.transport) as client:
            resp = await client.get(BRAVE_URL, params=params, headers=headers)
        if resp.status_code >= 400:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text[:200]}")
        data = resp.json()
        rows = ((data.get("web") or {}).get("results")) or []
        out: list[WebResult] = []
        for row in rows:
            url = (row.get("url") or "").strip()
            if not url:
                continue
            out.append(
                WebResult(
                    title=_clean(row.get("title") or url, 140),
                    url=url,
                    snippet=_clean(row.get("description") or ""),
                    provider="brave",
                )
            )
        return out[:max_results]
