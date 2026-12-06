# Architettura di riferimento

Come si costruisce un agent assist che ascolta, prende nota e suggerisce. Vale sia
che tu compri i pezzi sia che li scriva.

---

## 1. Flusso

```
 Cliente ── PSTN/SIP ──► Centralino ──► trunk/SIP REC o Twilio Media Streams
                                              │
                                              ▼  PCM 16 kHz
                                   ┌──────────────────────┐
                                   │  Gateway audio        │  codec, VAD, barge-in,
                                   │  (Node/Python)        │  riconnessione, mute
                                   └──────────┬───────────┘
                                              │ WebSocket (chunk 20–100 ms)
                                              ▼
                                   ┌──────────────────────┐
                                   │  ASR streaming        │  WhisperLiveKit /
                                   │  + diarizzazione      │  Deepgram / AssemblyAI
                                   └──────────┬───────────┘
                                              │ eventi: partial / final / speaker
                                              ▼
                     ┌────────────────────────────────────────────┐
                     │  Orchestratore                             │
                     │  ├─ trigger (fine turno, silenzio, intent)  │
                     │  ├─ retrieval KB (pgvector, top-5)          │
                     │  ├─ contesto cliente (CRM)                  │
                     │  └─ LLM → JSON {say, do, source, conf}      │
                     └───────┬───────────────────────┬────────────┘
                             │                       │
                    WebSocket│                       │ async
                             ▼                       ▼
                  ┌──────────────────┐    ┌──────────────────────┐
                  │ Pannello agente   │    │ Post-call             │
                  │ (Next.js)         │    │ summary, ticket, QA   │
                  └──────────────────┘    └──────────────────────┘
```

---

## 2. Il pezzo 1: far entrare l'audio (il più sottovalutato)

Tre modi, in ordine di semplicità:

| Metodo | Come | Pro | Contro |
|---|---|---|---|
| **Due canali separati** | Il centralino manda agente su un canale e cliente sull'altro (SIP REC, o split stereo) | **Sai già chi parla**: niente diarizzazione, metà della complessità | Serve che il centralino lo supporti |
| **Mix mono + diarizzazione** | Un solo flusso, il modello distingue gli speaker | Funziona con qualsiasi sorgente | Errori quando si parlano sopra; costa di più (add-on) |
| **Microfono del PC** | L'app dell'agente cattura l'audio di sistema | Zero integrazione col centralino, buono per la PoC | Qualità variabile, niente cuffia = rimbombo |

**Consiglio pratico:** se puoi scegliere, prendi i **due canali**. WhisperLiveKit,
Aavaaz e Deepgram gestiscono il multicanale, e elimini una classe intera di bug.
Per un primo test, il microfono del PC è più che sufficiente.

Attenzione a: **barge-in** (quando l'agente interrompe il cliente, il buffer va
tagliato), **echo** (cuffie obbligatorie), **riconnessione** (una chiamata da 20
minuti cade almeno una volta).

---

## 3. Budget di latenza

L'agente guarda il pannello solo se il suggerimento arriva mentre il cliente sta
ancora parlando o subito dopo. Budget realistico:

| Fase | Target | Note |
|---|---|---|
| Chunking audio | 20–100 ms | Sotto i 20 ms non guadagni nulla |
| Trascrizione parziale | 200–500 ms | Deve essere *parziale*, non aspettare la frase completa |
| Trascrizione finale | 300–800 ms | AssemblyAI dichiara 307 ms di mediana |
| Retrieval (top-5 su pgvector) | 30–150 ms | Indice HNSW in memoria |
| LLM (300 token out) | 400–1.200 ms | Modello compatto + streaming |
| **Totale percepito** | **< 2 s p95** | Oltre, l'agente smette di leggere |

Regole che salvano la latenza:

- **Non chiamare l'LLM a ogni parola.** Trigger espliciti: fine turno del
  cliente, intento riconosciuto, 8 secondi di silenzio dell'agente.
- **Streaming dell'output**: mostra le prime 8 parole appena arrivano.
- **Prompt corto**: 2.000–3.000 token di contesto, non l'intera knowledge base.
- **Cache**: system prompt e policy sono identici a ogni richiesta → prompt
  caching (taglia anche il costo).

---

## 4. Il motore di suggerimento

### Trigger

```python
def should_suggest(state) -> bool:
    if state.customer_turn_ended and state.new_content_tokens > 8: return True
    if state.intent_changed:                                       return True
    if state.agent_silence_seconds > 8:                            return True
    if state.keyword in ESCALATION_WORDS:                          return True
    return False
```

### Contratto di output (rigido)

```json
{
  "say": "Le confermo che il rimborso è già partito il 3 marzo.",
  "do": "Apri pratica 48213 e verifica lo stato del bonifico",
  "source": "policy-rimborsi#2.1",
  "confidence": 0.82
}
```

Se `confidence < 0.6` o `source` è vuoto, il pannello **non mostra nulla** invece
di mostrare qualcosa di plausibile. Un suggerimento sbagliato costa più di
nessun suggerimento.

### Prompt (struttura che funziona)

```
Sei un assistente per operatori di call center. Non parli col cliente:
suggerisci all'operatore cosa dire.

CONTESTO CHIAMATA
Trascrizione (ultimi 90 s): {{transcript}}
Cliente: {{crm_summary}} — pratica {{ticket_id}}

CONOSCENZA (unica fonte ammessa)
{{top5_articoli}}

REGOLE
- Rispondi SOLO con informazioni presenti in CONOSCENZA.
- Se la risposta non c'è, restituisci {"say": null, "do": "escalation a supervisor"}.
- Massimo 2 frasi, italiano formale, nessuna promessa non scritta nella policy.
- Indica sempre l'articolo usato in "source".
```

Tre cose che fanno la differenza fra un demo e un prodotto:

1. **Il "no" esplicito.** Il modello deve poter dire "non lo so". senza questo,
   inventa.
2. **Le policy, non le FAQ.** Il valore è sapere *cosa fare* (procedura), non
   ripetere l'articolo.
3. **La memoria della chiamata.** Se il cliente ha già detto il numero d'ordine
   due minuti fa, il suggerimento deve usarlo.

---

## 5. Note automatiche e post-chiamata

Durante la chiamata, il sistema compila i campi del ticket man mano che li sente
(con estrema prudenza: solo pattern affidabili come numeri pratica, IBAN, date).
A fine chiamata:

- riassunto in 5 righe (input: trascrizione completa, output: modello compatto);
- **disposition** scelta da una lista chiusa (non testo libero);
- tag di QA (tono, identificazione, compliance);
- salvataggio con retention dichiarata.

Costo di questa fase: trascurabile (una chiamata al LLM per conversazione).

---

## 6. Modello dati minimo

```sql
calls        (id, started_at, agent_id, customer_ref, direction, duration_s, recording_url)
turns        (id, call_id, ts_ms, speaker, text, is_final)
suggestions  (id, call_id, turn_id, say, do, source, confidence, shown_at, accepted_at)
kb_articles  (id, title, body, updated_at, embedding vector(1536))
tickets      (id, call_id, fields jsonb, summary, disposition)
audit_log    (id, actor, action, entity, ts)
```

Nota: `accepted_at` in `suggestions` è il campo più prezioso che hai. Ti dice se
il prodotto funziona, e nessun fornitore SaaS te lo dà volentieri.

---

## 7. Stack consigliato (2026)

| Pezzo | Scelta | Alternativa |
|---|---|---|
| Gateway audio | Node/TS + `ws` | Python + FastAPI |
| ASR live | WhisperLiveKit (self-host) | Deepgram Nova-3 (API) |
| LLM | modello compatto per i suggerimenti, flagship per il riassunto | on-prem con vLLM se i dati non escono |
| Vector DB | Postgres + pgvector | Qdrant |
| UI | Next.js + WebSocket | Electron se deve stare sopra il CRM desktop |
| Codec | `alaw`/`ulaw` (G.711) se SIP | Opus se WebRTC |

Tutto il resto (Kafka, Spark, microservizi) serve solo sopra i ~200 agenti. Per
10 agenti un processo Python e un Postgres bastano: aggiungere Kafka all'inizio è
il modo più comune di non finire mai la PoC.

---

## 8. Sicurezza e privacy by design

- **Redazione PII** prima dell'LLM (nomi, carte, codici fiscali) e ripristino
  dopo, oppure add-on del fornitore ASR.
- **Nessun training sui dati**: verifica nel DPA, non fidarti della pagina
  marketing.
- **Retention per tipo**: audio 30–90 giorni, trascritti 6–12 mesi, suggerimenti
  aggregati senza testo.
- **Accesso**: registrazioni solo a ruoli espliciti, con log.
- **Cifratura** a riposo e in transito; chiavi tue se possibile.
- **Escape hatch**: un interruttore che spegne l'AI in una chiamata, senza
  perdere la trascrizione.

---

## 9. Rilascio in tre fasi

| Fase | Durata | Cosa vede l'agente | Come misuri |
|---|---|---|---|
| **Shadow** | 2–4 settimane | Nulla. I suggerimenti vanno solo al supervisore | Confronto con la chiamata reale, tasso di errore |
| **Assist** | 1–2 mesi | Pannello con suggerimenti + fonte | Tasso di accettazione, AHT |
| **Trust** | dopo | Note automatiche e compilazione ticket | Tempo risparmiato, errori |

Non saltare la fase shadow: è l'unica che ti dice se il sistema sta inventando,
e costa zero in reputazione.
