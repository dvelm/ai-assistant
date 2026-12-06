from __future__ import annotations

import asyncio

import httpx

from copilot.deepfetch import DeepFetch, extract_text


def test_extract_text_prefers_article_paragraphs():
    html = """
    <html><head><title>Politica resi</title></head>
    <body>
      <nav>Home | Chi siamo | Contatti</nav>
      <article>
        <h1>Resi</h1>
        <p>Il cliente può restituire il prodotto entro trenta giorni dalla consegna, senza motivazione.</p>
        <p>Il rimborso viene emesso entro quattordici giorni lavorativi dalla ricezione del reso.</p>
      </article>
      <footer>Copyright</footer>
    </body></html>
    """
    title, text = extract_text(html)
    assert title == "Politica resi"
    assert "trenta giorni" in text
    assert "quattordici giorni" in text
    assert "Copyright" not in text


def test_extract_text_falls_back_to_description():
    html = '<html><head><title>X</title><meta name="description" content="Breve descrizione utile."></head><body></body></html>'
    _title, text = extract_text(html)
    assert "Breve descrizione" in text


def test_deep_fetch_success_and_errors():
    def handler(request: httpx.Request) -> httpx.Response:
        if "ok" in str(request.url):
            return httpx.Response(
                200,
                text="<html><head><title>OK</title></head><body><article><p>"
                + "Testo utile della pagina. " * 20
                + "</p></article></body></html>",
                headers={"content-type": "text/html; charset=utf-8"},
            )
        return httpx.Response(403, text="no", headers={"content-type": "text/html"})

    fetcher = DeepFetch(transport=httpx.MockTransport(handler))
    outcome = asyncio.run(fetcher.fetch(["https://example.it/ok", "https://example.it/bad"], limit=3))
    assert len(outcome.pages) == 2
    pages = {p.url: p for p in outcome.pages}
    assert pages["https://example.it/ok"].ok is True
    assert "Testo utile" in pages["https://example.it/ok"].text
    assert pages["https://example.it/bad"].error.startswith("HTTP 403")
    assert len(outcome.usable) == 1


def test_deep_fetch_skips_non_http_and_dedupes():
    fetcher = DeepFetch(transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    outcome = asyncio.run(fetcher.fetch(["ftp://x", "https://a", "https://a"], limit=3))
    assert [p.url for p in outcome.pages] == ["https://a"]
