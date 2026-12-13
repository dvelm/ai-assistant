# Guida rapida — 5 minuti per partire

## 1. Installa (una volta sola)

```bash
cd ai-assistant/app
python -m pip install -r requirements.txt
python scripts/setup_asr_cohere.py
```

(Se hai clonato il repository, la cartella `app/` è già quella giusta.)

Serve Python 3.11+ e una connessione per scaricare il modello di trascrizione
al primo avvio (~0,9 GB con il default Cohere Nano). Il terzo comando prepara
l'interprete per Cohere: senza, restano disponibili solo i modelli Whisper.

## 1b. Scegli il modello di trascrizione (opzionale)

**Impostazioni → Modello**. Il default è **Cohere Transcribe 2 Nano**, quello con
il tag `★ consigliato`: 0,9 GB, 13× il tempo reale su CPU, qualità alta. Le altre
voci mostrano peso e velocità misurata, così la scelta è esplicita:

| Voce | Quando usarla |
|---|---|
| Cohere Transcribe 2 Nano ★ | default: veloce e preciso |
| Cohere Transcribe 2 (2B) | audio molto difficile; 4,3 GB e 1–2 s per turno |
| Whisper small / base / tiny | alternative senza l'interprete Cohere; accettano hotword |
| Whisper medium / large-v3-turbo | più lenti del tempo reale su questa CPU |

**Scarica modello** porta i pesi in locale senza attivare il modello. La scritta
accanto dice se è già scaricato.

## 2. Avvia

```bash
python run.py
```

Si apre una finestra Chrome in modalità app. Se non si apre, vai su
`http://127.0.0.1:8760`.

## 3. Scegli l'audio

- **Microfono** se parli tu al PC.
- **Audio di sistema** se la chiamata esce dalle casse/cuffie (loopback WASAPI).
- **Entrambi**: microfono + audio del PC. Con **Separa operatore e cliente** (default)
  girano due trascrizioni: il microfono è `Operatore`, il loopback è `Cliente`.
  Con **Mix unico** resta una sola trascrizione etichettata «Chiamata».

Poi premi **Avvia**. Se il livello resta a −∞, controlla il mute e i permessi
microfono di Windows. Con le casse accese il microfono risente il cliente: usa le
cuffie, altrimenti la stessa frase compare due volte.

## 4. Aggiungi la documentazione

Metti i file in `app/docs/` (PDF, Markdown, TXT, HTML) e premi
**Impostazioni → Documenti → Reindicizza**.

Il copilota usa i passaggi più pertinenti come fonte primaria. La cartella si può
cambiare dallo stesso pannello. Dettagli: `docs/LEGGIMI.md`.

## 5. Scegli il modello (e le chiavi)

**Impostazioni → Provider**

L'app parte con **Kilo Gateway + NVIDIA Nemotron 3.5 Super VL (free)** già selezionato:
serve solo incollare la chiave Kilo nel provider (form «Modifica») e premere **Testa**.
Per un altro servizio: **Aggiungi provider** (OpenAI o Anthropic compatibile, base URL,
chiave), poi **Aggiungi modello** con l'ID esatto — il pulsante **Scopri** lo importa
dal `GET /models` del provider. Il menu «Modello attivo» cambia modello senza riavvii.

| Cosa | Dove |
|---|---|
| LLM (Kilo, OpenAI, Groq, OpenRouter, Anthropic, Ollama…) | Provider → modello attivo |
| Ricerca web | Impostazioni → Documenti → Tavily API key e Brave API key → **Testa ricerca web** |

Le chiavi stanno in `data/secrets.json` e non vengono mai rimandate al browser.
Senza chiave LLM l'app funziona in **modalità demo**: trascrive davvero, i
suggerimenti sono locali e marcati DEMO.

## 5c. Registrazione e log

In **Impostazioni → Audio** sono attivi di default **Registra l'audio su disco** e
**Salva il log della chiamata**. Ogni «Avvia» crea una chiamata nuova:

- `data/recordings/<data>_<ora>/operatore.wav` e `cliente.wav` (16 kHz mono, file
  nuovi ogni 10 minuti, senza interrompere la cattura);
- `data/calls/<data>/<ora>.jsonl` + `.md` con timestamp di ogni turno, i suggerimenti
  e, alla chiusura, i percorsi dei file audio.

La trascrizione continua mentre il LLM cerca sul web o scrive: i turni nuovi vanno in
coda e la richiesta successiva parte appena la precedente è finita.

## 5b. Come arrivano le risposte

Se il web viene interrogato, la prima card è un'**ANTEPRIMA** costruita sui frammenti
di ricerca: compare in pochi secondi. Subito dopo l'app scarica le pagine citate e
conferma o corregge: la card diventa **CONFERMATA** oppure **CORRETTA**. Se le pagine
non sono leggibili resta l'anteprima. Si controlla da **Documenti → Risposta immediata**
e **Scarica le pagine citate**.

## 6. Prova senza microfono

**Impostazioni → Interfaccia → Demo IT / Demo EN**: riproduce un WAV di prova
nella pipeline completa (VAD → trascrizione → suggerimento). Utile per verificare
tutto prima di una chiamata vera.

---

## Dove vanno messe le cose

| Cosa | Percorso |
|---|---|
| Documentazione aziendale | `app/docs/` (modificabile) |
| Impostazioni | `app/data/config.json` |
| Provider e modelli | `app/data/providers.json` |
| Chiavi API | `app/data/secrets.json` (permessi 600) |
| Registrazioni audio | `app/data/recordings/` |
| Log chiamate | `app/data/calls/` |
| Modelli Whisper | `app/models/` |
| VAD Silero | `app/models/silero_vad.onnx` (incluso) |

## Comandi utili

```bash
python run.py --no-window          # solo server, apri l'URL a mano
python -m copilot.selftest         # controlli + numeri misurati (RTF, latenza)
python scripts/audio_probe.py      # mic e loopback: frame, livelli, errori
python scripts/audio_e2e.py        # playback reale → loopback → trascrizione
python scripts/call_sim.py --scenario apple   # chiamata TTS reale (apple/microsoft/auto/web)
python -m pytest -q                # suite completa
```

## Problemi frequenti

| Sintomo | Soluzione |
|---|---|
| Livello audio a −∞ | microfono muto o permessi Windows; prova `audio_probe.py` |
| Nessun audio di sistema | serve Windows + dispositivo loopback; scegli "Altoparlanti" |
| Primo avvio lento | sta scaricando il modello: lascia la finestra aperta |
| `small` troppo lento | usa `base` (o `tiny` per la demo) |
| "NON SO" nei suggerimenti | aggiungi i documenti giusti e premi Reindicizza |
| Web search muta | chiavi Tavily/Brave assenti o scadute; usa "Testa ricerca web" |
| Porta occupata | `python run.py --port 8800` |

## Privacy in una riga

Audio e documenti restano sul PC. Esce solo il testo del prompt verso il provider
LLM che scegli (niente, se usi Ollama o llama.cpp in locale). I risultati web
vengono presi da Tavily/Brave e marcati come non verificati.
