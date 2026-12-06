# Piano — Copilota live per call center (app locale)

**Domanda a cui risponde questo file:** perché nel preventivo c'era "un mese di dev",
se l'app si costruisce adesso?

**Risposta breve.** Il mese (in `COSTI.md`: 4–8 settimane di un full-stack) è la stima per
un *prodotto*: telefono/SIP, CRM, knowledge base, retention, DPA, valutazione. Questa app è
il **nucleo tecnico** di quel prodotto — audio → VAD → trascrizione streaming → LLM → schermo —
che è la parte rischiosa e quella che si può misurare. Il resto sono integrazioni, e si
possono fare solo dopo che il nucleo regge sul tuo audio. Quindi: prima il nucleo (questa
app), poi le 4–8 settimane di prodotto.

---

## 1. Obiettivo

Un'app desktop locale, avviabile con doppio clic, che:

1. ascolta una sorgente audio selezionabile (microfono, audio di sistema, o entrambi);
2. trascrive **in streaming** in italiano o inglese, mostrando testo parziale e finale;
3. manda il contesto a un LLM con API compatibili OpenAI e mostra la risposta **token per token**;
4. ha una finestra ridimensionabile, impostazioni complete, grafica curata;
5. funziona **senza API key** in modalità demo, così si può testare tutto il resto.

Non obiettivi (per ora): telefonia SIP, login multiutente, database, knowledge base, fatturazione.

---

## 2. Scelte tecniche e perché

| Pezzo | Scelta | Perché (dato alla mano) |
|---|---|---|
| Trascrizione | `faster-whisper` (CTranslate2), multilingua, int8 su CPU | Già installato (1.2.1 / ct2 4.8.0). README: `small` int8 = 1m42s per 13 min di audio con 8 thread (~7,6× realtime); sul nostro PC 24 core. |
| Modello default | `small` (poi `medium` / `large-v3-turbo`) | `small` è il miglior rapporto qualità/latenza per l'italiano conversazionale su CPU; `large-v3-turbo` ha il decoder a 4 layer ed è la scelta per streaming su GPU. |
| Parziali | ridecodifica del segmento in corso ogni ~0,8 s, `beam_size=1` | È la politica semplice che regge: il testo parziale si aggiorna, il finale si decode una volta con beam più alto. Evita di chiamare l'LLM a ogni parola. |
| VAD | Silero VAD v5 in ONNX (2,2 MB, incluso) + fallback energy e WebRTC VAD | Il VAD è ciò che decide la latenza percepita: senza, si decodifica silenzio e si allucina. Silero costa <1 ms per frame da 32 ms. |
| Fine turno | silenzio di 550 ms configurabile | Dato misurato: allungare l'end-silence riduce di ~8× i frammenti ("stub") al costo di <0,25 s di latenza. 550 ms è il compromesso. |
| Hotwords | campo "termini di dominio" passato come `hotwords` | Nomu prodotto e codici pratica sono dove i modelli generici sbagliano di più; `faster-whisper` supporta `hotwords` nativamente. |
| LLM | HTTP compatibile OpenAI (`/chat/completions`, SSE) | Un solo client per OpenAI, Groq, OpenRouter, Ollama, LM Studio, llama.cpp. Nessun lock-in. |
| Trigger | domanda rilevata / ogni turno / manuale (Ctrl+Spazio) | "Non chiamare l'LLM a ogni parola" è la regola che salva latenza e costo. |
| UI | HTML/CSS/JS serviti da FastAPI, finestra Chrome `--app` | Grafica di qualità senza framework né build step; finestra nativa ridimensionabile; il browser è già installato. Zero dipendenze UI. |
| Stato | un processo Python + un file JSON | Per 1 operatore non serve niente di più. |

Fonti: `../research/app-2026/` (faster-whisper, RealtimeSTT, Whisper-Streaming arXiv 2307.14743,
benchmark CPU bigiron, scaling live transcription, whisper.cpp stream).

---

## 3. Architettura

```
 mic / loopback WASAPI / mix
        │  PCM 16 kHz, frame 512 (32 ms)
        ▼
 ┌──────────────┐   pre-roll 200 ms    ┌────────────────────┐
 │ AudioCapture │ ───────────────────► │ StreamingPipeline  │
 │  (thread)    │                      │ VAD + segmentatore │
 └──────────────┘                      └──────┬─────────────┘
                                              │ job (partial | final)
                                              ▼
                                     ┌────────────────────┐
                                     │ Decode thread      │ faster-whisper
                                     │ beam 1 / beam 2    │
                                     └──────┬─────────────┘
                                            │ eventi (WS)
                    ┌───────────────────────┼───────────────────────┐
                    ▼                       ▼                       ▼
             UI trascrizione         LLM (async, SSE)        statistiche
             parziale/finale         suggerimento live       latenza, RTF
```

Eventi WebSocket: `status`, `level`, `partial`, `final`, `suggestion_start`,
`suggestion_delta`, `suggestion_done`, `error`, `stats`.

---

## 4. Milestone di questa sessione

1. Scheletro: config, audio, VAD, ASR, pipeline, server, UI.
2. Test unitari (config, VAD, prompt, SSE, trigger).
3. Test ASR reale su due WAV sintetizzati (IT e EN) + RTF misurato.
4. Test pipeline completa su file (parziali + finali + latenze).
5. Test server (REST + WebSocket) e UI in Chrome DevTools (rendering, impostazioni, demo).
6. Self-test CLI che produce un report leggibile.

---

## 5. Piano di test

| Livello | Cosa | Come | Criterio |
|---|---|---|---|
| Unit | config, trigger, prompt, parsing SSE | pytest | verdi |
| VAD | silenzio vs parlato | WAV fixture | silenzio <5% frame attivi, parlato >50% |
| ASR | IT + EN | `tiny` int8 sui due WAV | parole chiave presenti, RTF < 1 |
| Pipeline | file → eventi | feed a 8× | ≥1 parziale, ≥1 finale, latenza misurata |
| Server | REST + WS | TestClient | 200 + evento `hello` |
| UI | rendering, impostazioni, demo | Chrome DevTools MCP | nessun errore console, screenshot |

L'LLM reale si testa **dopo** l'inserimento della API key (endpoint `POST /api/llm/test`);
fino ad allora si testa il percorso con un server mock SSE e con la modalità demo.

---

## 6. Rischi

- **GPU occupata al 100%** (mining): default CPU, thread limitati a 8. La GPU si abilita solo
  a mano nelle impostazioni.
- **Primo download del modello** (75 MB–1,6 GB): stato "download" in UI, messaggio esplicito.
- **Loopback WASAPI**: se il dispositivo di sistema non è disponibile, l'app resta sul microfono
  e lo dice, non crasha.
- **Allucinazioni Whisper sul silenzio**: filtro sulle frasi note + VAD prima del decode.
- **API key in chiaro**: salvata in `data/secrets.json`, mai restituita al browser (solo `has_key`).
