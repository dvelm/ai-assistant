from __future__ import annotations

import asyncio

import httpx

from copilot.deepfetch import DeepFetch, extract_pdf, extract_text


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


def _make_pdf(text: str) -> bytes:
    """Costruisce un PDF minimale con una riga di testo, senza dipendenze."""
    safe = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
    stream = f"BT /F1 12 Tf 72 720 Td ({safe}) Tj ET".encode("latin-1")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = []
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out += f"{index} 0 obj\n".encode() + body + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objects) + 1}\n".encode() + b"0000000000 65535 f \n"
    for offset in offsets:
        out += f"{offset:010d} 00000 n \n".encode()
    out += (
        f"trailer\n<< /Size {len(objects) + 1} /Root 1 0 R >>\n"
        f"startxref\n{xref}\n%%EOF\n"
    ).encode()
    return bytes(out)


def test_extract_pdf_reads_text():
    data = _make_pdf("Il rimborso arriva entro quattordici giorni lavorativi dalla ricezione.")
    _title, text = extract_pdf(data)
    assert "quattordici giorni" in text


def test_deep_fetch_extracts_pdf_sources():
    data = _make_pdf("La garanzia copre due anni dalla data di acquisto del prodotto.")

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=data, headers={"content-type": "application/pdf"})

    fetcher = DeepFetch(transport=httpx.MockTransport(handler))
    outcome = asyncio.run(fetcher.fetch(["https://example.it/manuale.pdf"], limit=1))
    page = outcome.pages[0]
    assert page.ok is True
    assert "due anni" in page.text


def test_deep_fetch_flags_scanned_pdf():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=_make_pdf("x"), headers={"content-type": "application/pdf"})

    fetcher = DeepFetch(transport=httpx.MockTransport(handler))
    outcome = asyncio.run(fetcher.fetch(["https://example.it/scansione"], limit=1))
    assert outcome.pages[0].error.startswith("PDF senza testo")


def test_deep_fetch_skips_non_http_and_dedupes():
    fetcher = DeepFetch(transport=httpx.MockTransport(lambda r: httpx.Response(200)))
    outcome = asyncio.run(fetcher.fetch(["ftp://x", "https://a", "https://a"], limit=3))
    assert [p.url for p in outcome.pages] == ["https://a"]
