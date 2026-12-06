# Changelog

Tutte le modifiche rilevanti del progetto. Formato ispirato a
[Keep a Changelog](https://keepachangelog.com/it/1.1.0/), versioni `MAJOR.MINOR.PATCH`.

## [1.1.0] — 2026-12-06

### Added
- **Risposta in due fasi**: la bozza arriva subito dai frammenti della ricerca web,
  poi `deepfetch.py` scarica le pagine citate e un secondo passaggio LLM conferma o
  corregge. La UI marca la card come `ANTEPRIMA`, poi `CONFERMATA` o `CORRETTA`.
- **Registro provider e modelli** (`providers.py`): add/edit/delete da UI, protocollo
  OpenAI o Anthropic, base URL, header extra, chiave per provider, reasoning on/off,
  max token, modello attivo. Persistenza in `data/providers.json`, chiavi in
  `data/secrets.json`.
- **Kilo Gateway** come provider predefinito con `nvidia/nemotron-3.5-super-vl:free`
  (reasoning disattivato: primo token ~1,0–1,3 s).
- **Scoperta modelli** dal provider (`GET /models`) con datalist nella UI.
- Sezione **Provider** nelle impostazioni e riepilogo del modello attivo nella scheda LLM.
- `extract_text` con euristica articolo/`<main>` per il testo delle pagine.
- Test: registro provider, deep fetch, payload Anthropic, toggle reasoning,
  risposta bozza→verifica, endpoint CRUD.

### Changed
- Tavily passa a `search_depth=fast`: ~1,2 s invece di ~2,3 s sulla stessa query.
- La ricerca web parte **sempre** quando la documentazione locale non copre la domanda
  (modo `fallback`), non solo sotto una soglia.
- `Settings.to_public()` espone `registry`, `llm_ready`, `llm_model_label`, `llm_protocol`
  e maschera le chiavi dei provider.
- Il secondo passaggio misura la latenza dal modello, non dalla ricerca.

### Fixed
- Il drawer delle impostazioni restava `aria-hidden` e invisibile agli screen reader.
- Le chiavi dei provider non vengono più cancellate quando si salvano le impostazioni.
- Le chiavi Tavily/Brave vengono preservate dal salvataggio delle chiavi provider.

## [1.0.0] — 2025-12-05

### Added
- Prima versione: cattura audio (mic/loopback/mix), VAD Silero/WebRTC/energia,
  faster-whisper in streaming, suggerimenti LLM OpenAI-compatibili in SSE,
  knowledge base locale BM25, ricerca Tavily→Brave, UI senza build, test e selftest.
