# Changelog

Tutte le modifiche rilevanti del progetto. Formato ispirato a
[Keep a Changelog](https://keepachangelog.com/it/1.1.0/), versioni `MAJOR.MINOR.PATCH`.

## [1.3.0] — 2026-12-13

### Added
- **Catalogo dei modelli di trascrizione** con tag di prestazioni misurati su questa CPU
  (peso, velocità, qualità, limiti). Il modello consigliato, **Cohere Transcribe 2 Nano**,
  è anche il default: 13× il tempo reale contro 2,7× di Whisper small, e testo migliore.
- **Secondo motore: Cohere Transcribe 2** (Nano e 2B) via `transformers>=5.27`, in un
  processo figlio con un interprete dedicato (`data/venv-cohere`). L'ambiente Python
  principale non viene toccato; `scripts/setup_asr_cohere.py` prepara l'interprete.
- **Scarica modello** in Impostazioni → Modello: porta i pesi in locale senza cambiare il
  modello in uso, con stato «già scaricato / da scaricare» accanto al menu.
- Nuove API `GET /api/asr/models` e `POST /api/asr/download`; lo snapshot espone modello
  attivo, catalogo e stato del download.
- Benchmark ripetibile `scripts/asr_bench.py` con `--dtype` (`float32`/`bfloat16`) e
  `scripts/run_bench_all.sh` per confrontare tutti i modelli sulle stesse clip.

### Changed
- Default di trascrizione da `small` a `cohere-nano`. I modelli Whisper restano nel menu
  con le stesse impostazioni di int8/thread/beam; gli hotword valgono per Whisper, mentre
  per Cohere resta la correzione deterministica dei nomi prodotto.
- README, guida rapida e changelog aggiornati con la tabella dei tempi e il setup Cohere.

### Test
- 106 test veloci verdi, inclusi catalogo (un solo consigliato = default), fallback su
  modello sconosciuto, rilevamento download e tag esposti nelle impostazioni pubbliche.
- Prova end-to-end dell'app: modello Cohere Nano caricato in 2,8 s, demo con trascrizione
  corretta (latenza finale 1,7 s, RTF 0,11) e suggerimento LLM reale.

## [1.2.3] — 2026-12-13

### Added
- **Contesto completo della chiamata**: ogni richiesta al LLM porta la trascrizione
  dall'inizio della conversazione e le risposte già date, non più solo gli ultimi turni.
- **Compattazione automatica**: quando il prompt supera la finestra del modello, i turni
  vecchi vengono fusi in un riassunto (dati, richieste, domande aperte, cose da fare) e gli
  ultimi restano in chiaro. Se il fornitore rifiuta il prompt per lunghezza, la
  compattazione viene rifatta e la richiesta riparte una volta.
- Le risposte precedenti restano tutte accessibili nella chiamata (prima si fermavano a 30).

### Fixed
- **Risposta aggiornata completa**: la verifica deve riportare tutte le sezioni della bozza,
  compresa la lista numerata delle cose da fare, senza riassumere o accorciare.
- Test: contesto intero, riassunto, risposte già date, budget e ripiego senza LLM.

## [1.2.2] — 2026-12-13

### Added
- **Verifica anche sui PDF**: `deepfetch.py` estrae il testo dai PDF citati dalla ricerca
  (fino a 12 pagine, 4000 caratteri) con `pypdf`, quindi la seconda risposta può confermare
  o correggere anche quando la fonte è un PDF invece di una pagina HTML. Un PDF scansionato,
  senza testo, viene segnalato come tale e non blocca la verifica.
- Test: estrazione da PDF costruito nel test e deep fetch di una fonte PDF.

### Fixed
- `pypdf` mancava da `requirements.txt`, benché README e guida lo dichiarassero incluso:
  senza di lui l'indicizzazione dei PDF e la verifica delle fonti PDF non funzionavano.
- **WAV leggibili anche dopo un `kill`**: la registrazione aggiorna l'header su disco ogni
  5 s, quindi il file resta apribile fino a quel punto invece di avere dimensioni a zero.

## [1.2.1] — 2026-12-06

### Added
- **Verdetto esplicito sulla verifica**: la seconda risposta è `CONFERMATA` quando i dati
  della bozza sono corretti (può aggiungere dettagli) e `CORRETTA` solo quando un dato era
  sbagliato. La bozza resta `ANTEPRIMA`.
- **Hotwords predefiniti** per il dominio assistenza (AppleCare, iPhone, Microsoft 365,
  garanzia, batteria, fattura, pratica) e correzione deterministica dei nomi prodotto
  (`pulcare plus` → `AppleCare Plus`).
- Prompt di sistema orientato a linee guida e contesto: applica le procedure interne,
  ricostruisce i dati già raccolti e chiede per primi quelli obbligatori mancanti.
- Avviso in Impostazioni: la GPU può essere occupata da mining, verificare prima di CUDA.

### Fixed
- Testo parziale in trascrizione: bolla dedicata, etichetta parlante, parole in linea e
  sempre sotto le righe finali (prima finiva in una colonna stretta, una parola per riga).
- Silenzio con hotwords: soglia RMS prima del decode per evitare parole inventate.

## [1.2.0] — 2026-12-06

### Added
- **Registrazione continua** (`recorder.py`): ogni frame catturato finisce in WAV
  16 kHz mono, un file per canale (`operatore`, `cliente`, `mix`), con rotazione ogni
  10 minuti e scrittura fuori dal percorso VAD/ASR.
- **Log per chiamata** (`calllog.py`): `.jsonl` + `.md` in `data/calls/`, con timestamp
  per ogni turno, parlante, canale, suggerimenti, fonti e percorsi delle registrazioni.
  Ogni «Avvia» apre una chiamata nuova e azzera il contesto precedente.
- **Canali separati** con sorgente «Entrambi»: due pipeline indipendenti, microfono =
  `Operatore` e loopback = `Cliente`; opzione «Mix unico» per il comportamento vecchio.
- **Coda delle richieste LLM**: non si cancella più una ricerca/verifica in corso; i nuovi
  turni aspettano e usano il contesto aggiornato.
- UI: selettore canali, toggle registrazione/log, cartelle e durata dei file.
- `scripts/call_sim.py`: simulazione di chiamata con voce SAPI italiana, verifica di
  trascrizione, suggerimenti, registrazione e log (scenari Apple, Microsoft, auto, web).
- Test: registrazione/rotazione WAV, log, routing dei canali, coda dei suggerimenti,
  conservazione delle chiavi.

### Fixed
- **Le chiavi API non spariscono più**: un salvataggio con campi vuoti non sovrascrive
  `secrets.json`; la rimozione richiede un flag esplicito. Vale per LLM, Tavily e Brave.
- Il rilevamento delle domande riconosce anche «mi confermate», «vorrei sapere»,
  «rientra nella garanzia», «mi serve» e simili, senza dipendere dal punto interrogativo.
- La trascrizione non si mescola più tra chiamate diverse.

### Changed
- In modalità «Entrambi» il default è la separazione dei canali (prima era il mix).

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
- Il salvataggio della configurazione non azzera più i segreti già presenti.

## [1.0.0] — 2025-12-05

### Added
- Prima versione: cattura audio (mic/loopback/mix), VAD Silero/WebRTC/energia,
  faster-whisper in streaming, suggerimenti LLM OpenAI-compatibili in SSE,
  knowledge base locale BM25, ricerca Tavily→Brave, UI senza build, test e selftest.
