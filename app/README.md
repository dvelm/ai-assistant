# Copilota Live — assistente realtime per call center

App locale che **ascolta la chiamata, la trascrive in streaming e suggerisce all'operatore
cosa dire e cosa fare**, usando un LLM qualsiasi con API compatibile OpenAI o Anthropic.

È il nucleo tecnico descritto in `../ARCHITETTURA.md`: audio → VAD → trascrizione →
LLM → schermo. Gira su un PC, senza server e senza telefono.

Due cose la distinguono da un wrapper attorno a una chat:

1. **Risposta in due fasi.** La ricerca web produce subito una bozza dai frammenti
   (marcata `ANTEPRIMA`); in parallelo l'app scarica le pagine citate e un secondo
   passaggio LLM conferma o corregge la risposta (`CONFERMATA` / `CORRETTA`).
2. **Provider e modelli si gestiscono dalla UI.** Kilo Gateway con NVIDIA Nemotron 3.5
   Super VL (free) è il default; OpenAI, Groq, OpenRouter, Anthropic, Ollama, LM Studio
   e llama.cpp sono già pronti, e se ne possono aggiungere altri senza toccare il codice.

![flusso](https://img.shields.io/badge/audio-VAD%20%2B%20faster--whisper%20%2B%20LLM-10b981)

---

## Avvio rapido

```bash
cd app
python -m pip install -r requirements.txt
python scripts/setup_asr_cohere.py   # una volta sola: interprete per Cohere Transcribe 2
python run.py
```

Il secondo comando serve solo ai modelli Cohere: crea `data/venv-cohere` con
`transformers>=5.27` e lascia intatto il Python principale. I modelli Whisper
funzionano senza.

Si apre una finestra Chrome in modalità app (ridimensionabile, senza barra degli indirizzi)
su `http://127.0.0.1:8760`. `--no-window` avvia solo il server, `--port 8800` cambia porta.

Guida passo-passo per la prima configurazione: [`GUIDA_RAPIDA.md`](GUIDA_RAPIDA.md).

Requisiti: Python 3.11+, Windows (per il loopback WASAPI), connessione per il primo download
del modello. La GPU è opzionale: il default è CPU `int8` con 8 thread.

## Cosa sa fare

| Funzione | Dettaglio |
|---|---|
| Sorgente audio | microfono, **audio di sistema** (loopback WASAPI), o entrambi con **canali separati** |
| Registrazione | ogni frame va su disco in WAV 16 kHz mono, un file per canale, rotazione ogni 10 min |
| Log chiamata | JSONL + Markdown con timestamp: inizio, ogni turno, suggerimenti, file audio |
| Trascrizione | catalogo di modelli (Cohere Transcribe 2 Nano/2B, Whisper tiny→turbo), parziali ogni ~0,8 s + finale per turno; ogni voce mostra il tag di prestazioni |
| Lingua | italiano / inglese / auto |
| Turni | VAD Silero (incluso), fine turno a 550 ms di silenzio, pre-roll 200 ms |
| Suggerimenti | LLM OpenAI/Anthropic-compatibile in streaming, formato `COSA DIRE / COSA FARE / DA CHIEDERE` |
| Documentazione | legge PDF/Markdown/TXT/HTML da `docs/`, ricerca BM25 locale, cita `[D1]` |
| Ricerca web | **Tavily** come primo motore, **Brave** come fallback automatico |
| Verifica | la bozza dai frammenti viene confermata o corretta sul testo delle pagine |
| Provider | registro modificabile da UI: protocollo, base URL, chiave, modelli, reasoning |
| Fonti | chip sotto ogni card: documento (percorso) o URL web cliccabile |
| Trigger | domanda rilevata, ogni turno, oppure manuale (`Ctrl+Spazio`) |
| Demo | senza API key: suggerimenti locali marcati DEMO, così si testa tutta la UI |
| Hotwords | glossario predefinito (AppleCare, iPhone, Microsoft 365, …) passato a Whisper, più correzione deterministica dei nomi prodotto |
| Finestra | ridimensionabile, split trascrizione/suggerimenti trascinabile, tema e accento |
| Privacy | audio, trascrizioni e documenti restano locali; escono solo il prompt verso l'LLM e le query web, se attive. Registrazioni e log su disco sono attivi di default: disattivabili in Impostazioni → Audio |

## Impostazioni (tutte in-app, Ctrl+,)

**Audio** — sorgente, canali con «Entrambi» (separati o mix), dispositivo di ingresso,
loopback, guadagno, registrazione continua su disco, log chiamata, cartelle e durata dei
file, backend VAD, sensibilità, silenzio di fine turno, parlato minimo, durata massima del
turno.

**Modello** — modello di trascrizione, device (`cpu`/`cuda`/`auto`), precisione
(`int8`, `float16`, `int8_float16`), lingua, thread CPU, beam finale, intervallo parziali,
hotwords, filtro allucinazioni. Il default è **Cohere Transcribe 2 Nano su CPU**, il modello
consigliato dal catalogo; la GPU può essere occupata da mining o altri processi, quindi
passare a CUDA solo dopo aver verificato che sia libera.

Ogni voce del menu riporta peso e tag misurato (velocità, qualità, limite): `★ consigliato`
segna il default. Il pulsante **Scarica modello** porta i pesi in locale senza cambiare il
modello in uso; la scritta accanto dice se è già scaricato. Cohere non accetta hotword:
per i nomi di prodotto la correzione deterministica (`AppleCare`, `Microsoft`) resta attiva
anche lì.

**LLM** — modello attivo, temperatura, max token, trigger, debounce, righe di contesto,
prompt di sistema, test di connessione.

**Provider** — elenco dei provider con protocollo, base URL, chiave mascherata e numero di
modelli; form per aggiungere o modificare un provider (OpenAI o Anthropic, header extra,
reasoning on/off, chiave); elenco modelli con «Usa», modifica ed eliminazione; «Scopri»
importa gli ID dal `GET /models` del provider; selettore del modello attivo.

**Documenti** — cartella della documentazione (default `app/docs`), reindicizza, on/off,
passaggi usati, modo ricerca web (`fallback` / `always` / `off`), risultati web, chiavi
Tavily e Brave, test della ricerca, risposta rapida e verifica deep-fetch. In modo
`fallback` il web parte **sempre** quando nessun documento copre la domanda (o il migliore
ha punteggio BM25 < 1,8); `off` lo disattiva del tutto.

**Interfaccia** — lingua, colore, dimensione testo, testo parziale on/off, demo IT/EN.

### API key

Il modello predefinito è **NVIDIA Nemotron 3.5 Super VL (free)** via **Kilo Gateway**:
base URL `https://ai-gateway.kilo.ai/api/v1`, modello `nvidia/nemotron-3.5-super-vl:free`,
reasoning disattivato (senza, il primo token arriva dopo ~3,2 s invece di ~1,3 s).

| Provider | Base URL | Note |
|---|---|---|
| Kilo Gateway | `https://ai-gateway.kilo.ai/api/v1` | una chiave, centinaia di modelli; il default |
| OpenAI | `https://api.openai.com/v1` | `sk-…` |
| Anthropic | `https://api.anthropic.com` | protocollo Messages, `x-api-key` |
| Groq | `https://api.groq.com/openai/v1` | molto veloce, tier gratuito |
| OpenRouter | `https://openrouter.ai/api/v1` | un solo client per molti modelli |
| Ollama | `http://127.0.0.1:11434/v1` | nessuna chiave, tutto locale |
| LM Studio | `http://127.0.0.1:1234/v1` | nessuna chiave |
| llama.cpp | `http://127.0.0.1:8080/v1` | nessuna chiave |

La chiave è salvata in `data/secrets.json` (permessi 600) e **non viene mai rimandata al
browser**: l'API espone solo `has_api_key` e le ultime 4 cifre. Lo stesso file contiene
`tavily_api_key` e `brave_api_key` (o si usano le env `TAVILY_API_KEY` / `BRAVE_API_KEY`).

### Documentazione e web

Metti i file in `app/docs/` (sottocartelle incluse) e premi **Documenti → Reindicizza**.
Formati: `.md`, `.txt`, `.rst`, `.html`, `.pdf` (serve `pypdf`). L'indicizzazione è locale,
nessun embedding e nessuna chiamata di rete; i passaggi scelti finiscono nel prompt come
fonti primarie. Dettagli e consigli: [`docs/LEGGIMI.md`](docs/LEGGIMI.md).

Ordine della ricerca web: se la chiave Tavily è presente si prova Tavily; se risponde con
errore o zero risultati si passa a Brave. Ogni risultato è marcato «non verificato» nel
prompt, così l'LLM preferisce i documenti interni.

Ogni richiesta al modello porta la **trascrizione intera dall'inizio della chiamata** e le
risposte già date, così il suggerimento resta coerente con quello che l'operatore ha già
letto. Se il prompt supera la finestra del modello, l'app compatta da sola i turni più
vecchi in un riassunto (con numeri, nomi, richieste e cose da fare) e tiene in chiaro gli
ultimi turni; la seconda risposta riceve la bozza completa e deve riportare tutte le
sezioni, lista dei passi compresa. Se il fornitore rifiuta comunque il prompt per lunghezza,
la compattazione viene rifatta in modo più aggressivo e la richiesta riparte una volta.
Le schede delle risposte precedenti restano visibili per tutta la chiamata e il log le
conserva su disco.

Quando il web viene usato, la prima risposta si basa sui frammenti ed è marcata
`ANTEPRIMA`. Subito dopo `deepfetch.py` scarica fino a 3 pagine (timeout 7 s, in parallelo),
ne estrae il testo leggibile — HTML oppure PDF, questi ultimi con `pypdf` fino a 12 pagine —
e un secondo prompt chiede all'LLM un verdetto esplicito:
`CONFERMATA` se i dati della bozza sono corretti (può aggiungere dettagli), `CORRETTA`
solo se un dato era sbagliato. La bozza resta `ANTEPRIMA`: il verdetto sta sulla seconda
card. La durata della verifica è mostrata sotto la card.

### Registrazione e log chiamata

La cattura è continua: nessun frame viene scartato quando il VAD tace o mentre il LLM
cerca e risponde. Ogni frame viene scritto da un thread separato in WAV 16 kHz mono, un
file per sorgente (`operatore.wav`, `cliente.wav`, `mix.wav`), con rotazione ogni 10 minuti
senza interruzioni. Con 48 kHz la cattura viene ricampionata, quindi il file resta 16 kHz.

Ogni «Avvia» apre una chiamata nuova: `calllog.py` scrive in `data/calls/AAAA-MM-GG/`
un `.jsonl` con un evento per riga e un `.md` leggibile. Ogni riga ha `ts` epoch e `clock`
`HH:MM:SS`, il parlante (`Operatore` / `Cliente`) e il canale. Alla chiusura il log
registra i percorsi dei WAV. Il log non dipende dalla UI: si può leggere mentre la
chiamata è in corso.

Con «Entrambi → Separa operatore e cliente» girano due pipeline indipendenti (VAD e
trascrizione separate): il microfono produce `Operatore`, il loopback produce `Cliente`.
Niente diarizzazione, nessun modello in più. Se il PC riproduce l'audio dalle casse, il
microfono risentirà la voce del cliente (eco): in quel caso usare cuffie o «Mix unico».

Le richieste al LLM sono serializzate: mentre una ricerca/verifica è in corso la
trascrizione continua e i nuovi turni finiscono in coda; la richiesta successiva parte
appena la corrente finisce, con il contesto aggiornato, senza cancellare la verifica a metà.

## Test

```bash
# unitari + server (veloci)
python -m pytest -q -m "not slow"

# trascrizione reale IT/EN + pipeline (scarica tiny, ~75 MB)
python -m pytest -q

# report leggibile con numeri misurati
python -m copilot.selftest --model tiny
```

Copertura: configurazione e clamp, VAD su parlato/silenzio, prompt e trigger, parsing SSE
(incluso errore 401) e Anthropic Messages, toggle reasoning, registro provider
(CRUD, mascheramento chiavi, persistenza), estrazione testo e deep fetch, ASR su due WAV
reali, pipeline completa (parziali, finali, latenza), documentazione (BM25, PDF/HTML,
reindex), fallback Tavily→Brave con transport finto, risposta bozza→verifica, REST + WebSocket,
registrazione/rotazione WAV, log chiamata, separazione dei canali, coda delle richieste LLM
e conservazione delle chiavi quando si salvano impostazioni senza chiavi.

## Struttura

```
app/
├─ run.py                  # avvio: server + finestra Chrome --app
├─ copilot/
│  ├─ config.py            # impostazioni, clamp, secrets
│  ├─ audio.py             # microfono, loopback WASAPI, mix, frame 16 kHz
│  ├─ vad.py               # Silero ONNX v5 → WebRTC → energia
│  ├─ asr.py               # motore ASR: due backend, anti-allucinazione, RTF
│  ├─ asr_models.py        # catalogo modelli: peso, tag, consigliato, download
│  ├─ asr_cohere.py        # client del processo Cohere (transformers >= 5.27)
│  ├─ cohere_worker.py     # processo figlio: carica Cohere una volta e trascrive
│  ├─ stream.py            # segmentazione, parziali/finali, thread decode
│  ├─ llm.py               # client OpenAI/Anthropic SSE, prompt, demo
│  ├─ providers.py         # registro provider/modelli + chiavi
│  ├─ recorder.py          # registrazione continua WAV per canale
│  ├─ calllog.py           # log chiamata JSONL + Markdown
│  ├─ knowledge.py         # documentazione locale: chunking + BM25
│  ├─ websearch.py         # Tavily → Brave, risultati normalizzati
│  ├─ deepfetch.py         # scarica ed estrae il testo delle pagine da verificare
│  ├─ server.py            # FastAPI + WebSocket + API
│  ├─ selftest.py          # controlli da terminale
├─ web/                    # index.html, styles.css, app.js (nessun build)
├─ docs/                   # documentazione dell'utente (LEGGIMI + policy di esempio)
├─ models/silero_vad.onnx  # VAD incluso (2,2 MB)
└─ tests/                  # pytest + WAV di prova
```

## Prestazioni

Misure fatte su questo PC (24 core, RTX 5070 Ti **occupata al 100% dal mining**: tutto
gira su CPU).

| Prova | Risultato |
|---|---|
| Trascrizione 10,2 s, `tiny` int8, 8 thread | 0,34 s → **RTF 0,03** (29× realtime) |
| Trascrizione 10,2 s, `small` int8, 8 thread | 1,95 s → **RTF 0,19** (5,2× realtime) |
| Latenza finale a velocità reale, `tiny` | **1,1 s** dal silenzio di fine turno al testo |
| Latenza finale a velocità reale, `small` | **2,1 s** |
| VAD Silero sul WAV di prova | 87,7% dei frame classificati come parlato |
| Loopback WASAPI con playback reale | 10,9 s registrati, RMS 0,37, trascrizione corretta |
| Primo caricamento `small` (in cache) | 2,1 s (con download: una volta sola, ~484 MB) |
| Primo caricamento `cohere-nano` (in cache) | 2,8 s |
| Primo caricamento `cohere-2b` (bf16, download 4,3 GB) | 64 s |
| Tavily `fast`, 4 risultati | **1,2 s** (con `basic`: 2,3 s) |
| Bozza Nemotron, primo token (web incluso) | **2,4 s** |
| Secondo passaggio dopo deep-fetch, primo token | **1,0 s** |
| Deep fetch di 3 pagine | 4,0 s, 9,7k caratteri estratti |

Il microfono di questo PC restituisce silenzio (mute o permessi Windows): l'app lo segnala
con un avviso, il loopback è stato verificato con un playback reale.

### Modelli di trascrizione sulla stessa CPU

10 clip reali da 33,7 s in totale (registrazione con parlato sporco e rumore di gioco),
8 thread, nessuna GPU. La velocità è il rapporto tra audio e tempo di decode: più alto è,
meno ritardo aggiunge alla trascrizione.

| Modello | Peso | Velocità | Tempo per clip | Note dal testo prodotto |
|---|---|---|---|---|
| **Cohere Transcribe 2 Nano** ★ | 0,9 GB | **13,1×** (2,56 s) | 0,15–0,50 s | italiano corretto; sbaglia solo dove l'audio è coperto dal gioco |
| Cohere Transcribe 2 (2B, bf16) | 4,3 GB | 2,8× (12,01 s) | 0,74–2,13 s | il migliore sui clip difficili («apocalisse zombie», «mi ci compro le armi») |
| Whisper tiny int8 | 75 MB | 11,3× (2,99 s) | 0,25–0,40 s | molto impreciso |
| Whisper base int8 | 0,15 GB | 7,0× (4,80 s) | 0,40–0,96 s | ripete frasi intere |
| Whisper small int8 (vecchio default) | 0,48 GB | 2,7× (12,68 s) | 1,20–1,37 s | inventa parole (`fattura`, `GTI`) |
| Whisper medium int8 | 1,5 GB | 1,0× (33,22 s) | 3,17–3,66 s | non meglio di nano, 13× più lento |
| Whisper large-v3 turbo int8 | 1,6 GB | 0,7× (47,29 s) | 4,63–4,81 s | troppo lento per il live |

Nessun WER con verità di riferimento: il confronto sul testo è a vista, sulle stesse clip.
Su 4 clip il 2B ha corretto la frase sbagliata dal Nano; costa però 5× il tempo e ~7 GB di
RAM in bf16, quindi resta l'opzione «qualità massima», non il default.

## Limiti noti

- **Eco con le casse.** Con «Entrambi → separati» il microfono può risentire l'audio
del PC: la voce del cliente comparirebbe anche come `Operatore`. Servono cuffie, oppure
il modo «Mix unico» (una sola trascrizione, etichetta «Chiamata»).
- **Kill del processo.** L'header dei WAV viene aggiornato su disco ogni 5 s, quindi anche
  un `kill` lascia file leggibili; si perde al massimo l'ultimo tratto non ancora scritto
  nell'header.
- **Nessuna telefonia.** L'audio arriva dal PC (microfono o uscita audio), non da SIP.
- **Verifica su HTML e PDF.** Le pagine protette da login e i PDF scansionati (senza testo)
  restano esclusi: la bozza viene mostrata come tale.
- **Primo avvio lento** se il modello non è in cache (download da Hugging Face).
- **Cohere richiede un interprete separato.** Senza `data/venv-cohere`
  (`scripts/setup_asr_cohere.py`) solo i modelli Whisper sono caricabili; l'app lo dice
  nel messaggio di errore.
- **Loopback**: se Windows non espone il dispositivo, l'app lo dice e resta sul microfono.
- **API key in chiaro sul disco** (file locale, permessi 600): è un compromise da valutare
  in azienda.
