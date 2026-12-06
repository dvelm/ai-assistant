from __future__ import annotations

from copilot.knowledge import KnowledgeBase, tokenize


def _write(path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def test_indexes_markdown_and_finds_passage(tmp_path):
    _write(
        tmp_path / "rimborsi.md",
        "# Politica rimborsi\n\n"
        "Il rimborso viene emesso sullo stesso metodo di pagamento entro 14 giorni "
        "lavorativi dalla ricezione del reso in magazzino. Per le carte di credito "
        "la banca può aggiungere altri 3-5 giorni.\n\n"
        "## Resi\n\n"
        "Il cliente può restituire un articolo entro 30 giorni dalla consegna, "
        "con imballo originale e senza segni d'uso.\n",
    )
    kb = KnowledgeBase(tmp_path)
    stats = kb.index()
    assert stats.files == 1
    assert stats.chunks >= 1
    assert stats.errors == []

    hits = kb.search("quanto tempo serve per il rimborso sulla carta")
    assert hits, "la ricerca deve trovare il documento sui rimborsi"
    assert hits[0].title.lower().startswith("politica")
    assert "14 giorni" in hits[0].text
    source = hits[0].to_source()
    assert source["kind"] == "doc"
    assert source["path"].endswith("rimborsi.md")


def test_txt_html_and_subfolders_are_indexed(tmp_path):
    _write(tmp_path / "spedizioni.txt", "Spedizione gratuita sopra 50 euro. " * 10)
    _write(
        tmp_path / "sotto" / "garanzia.html",
        "<html><body><h1>Garanzia</h1><p>La garanzia legale dura 24 mesi dalla consegna "
        "per tutti i prodotti elettronici venduti nel negozio online.</p>"
        "<script>var x = 1;</script></body></html>",
    )
    _write(tmp_path / "ignorami.docx", "non supportato")
    kb = KnowledgeBase(tmp_path)
    stats = kb.index()
    assert stats.files == 2
    hits = kb.search("quanto dura la garanzia legale")
    assert hits
    assert "24 mesi" in hits[0].text
    assert "var x" not in hits[0].text


def test_empty_or_missing_folder_is_safe(tmp_path):
    kb = KnowledgeBase(tmp_path / "non-esiste")
    stats = kb.stats()
    assert stats.files == 0
    assert stats.chunks == 0
    assert kb.search("qualsiasi cosa") == []


def test_reindex_picks_up_new_files(tmp_path):
    _write(tmp_path / "a.md", "Prima informazione sul reso. " * 8)
    kb = KnowledgeBase(tmp_path)
    assert kb.index().files == 1
    _write(tmp_path / "b.md", "Seconda informazione sul rimborso. " * 8)
    kb.reindex()
    assert kb.stats().files == 2


def test_tokenize_handles_accents_and_stopwords():
    tokens = tokenize("Perché il rimborso è più lento dell'ordine?")
    assert "rimborso" in tokens
    assert "perche" in tokens or "perché" not in tokens
    assert "il" not in tokens
    assert all(len(t) > 2 for t in tokens)
