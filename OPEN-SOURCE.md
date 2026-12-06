# Open source — repository da usare (e per cosa)

Nessuno di questi progetti fa *tutto* quello che ti serve. Sono mattoni che si
combinano bene tra loro. Licenze e stelle lette il **5 dicembre 2026** dai README
ufficiali.

---

## 1. Tabella

| Repository | Licenza | Cosa fa | A cosa ti serve |
|---|---|---|---|
| [WhisperLiveKit](https://github.com/QuentinFuxa/WhisperLiveKit) — 11,3k ★ | — | ASR streaming a latenza molto bassa (AlignAtt/SimulWhisper), **diarizzazione in tempo reale** (Streaming Sortformer), traduzione simultanea 200 lingue, API compatibili OpenAI e Deepgram | **Il cuore del pezzo 2.** È il punto di partenza migliore per un ASR self-hosted serio |
| [WhisperLive](https://github.com/collabora/WhisperLive) — 4,4k ★ | MIT | Server Whisper "quasi live" via WebSocket, hotwords, diarizzazione, client browser/iOS, Docker | Alternativa più semplice e "noiosa" (nel senso buono) a WhisperLiveKit |
| [Aavaaz](https://www.collabora.com/news-and-blog/news-and-events/introducing-aavaaz-self-hosted-production-ready-transcription-with-whisper.html) | MPL 2.0 | WhisperLive + access control, redaction, notifiche, nomi speaker, plugin, REST compatibile OpenAI, split dei canali stereo | La versione "produzione" di WhisperLive: utile se l'audio ha agente e cliente su canali separati |
| [RealtimeSTT](https://github.com/KoljaB/RealtimeSTT) — 10,3k ★ | Apache 2.0 | Libreria Python: VAD, wake word, trascrizione, "preview" a latenza bassissima | Il client che gira **sul PC dell'agente** o nel browser, senza server GPU condiviso |
| [ScribeCrate](https://github.com/hwdsl2/scribecrate) — 127 ★ | MIT | API di trascrizione OpenAI-compatible in Docker (CPU o CUDA), diarizzazione sherpa-onnx, SSE streaming | Trascrizione batch delle registrazioni per costruire la knowledge base e per la QA post-chiamata |
| [ConvoSeer](https://github.com/rb5015/ConvoSeer) | — | Demo di agent assist RAG: Whisper → Kafka → Spark Streaming → sentiment → vector search → GPT-4 → UI Streamlit | **Architettura di riferimento**: leggi il README prima di progettare il tuo |
| [backchannel](https://github.com/talberthoule/backchannel) — 15 ★ | MIT | Meeting assistant self-hosted: diarizzazione (Silero VAD + WeSpeaker), agenti LLM che estraggono obiezioni, domande, opportunità e action item **in tempo reale**, UI live | Il pattern più vicino a "cosa dico adesso": agenti specializzati con trigger diversi |
| [zabt.ai](https://github.com/afeef/zabt-ai) — 21 ★ | **AGPL v3** | Trascrizione + diarizzazione + riassunto LLM, `docker compose up`, Postgres incluso | Post-call (riassunto, note, ticket). Attento alla AGPL se lo esponi come servizio |
| [hap-voice](https://github.com/eatusc-personal/hap-voice) | — | Receptionist su Twilio Media Streams: codec G.711 scritto a mano, VAD, whisper.cpp, LLM, TTS | **Come far entrare l'audio di una telefonata** in una pipeline tua (il pezzo 1, il più sottovalutato) |
| [AWS Live Call Analytics + Agent Assist](https://github.com/aws-samples/amazon-transcribe-live-call-analytics) — 133 ★ | Apache-2.0 | Soluzione AWS completa: Transcribe, Comprehend, Bedrock, QnABot, integrazione Amazon Connect, summary a fine chiamata | Se decidi di stare su AWS: è un progetto distribuibile, non un giocattolo |

---

## 2. Lo stack minimo che funziona

Se dovessi partire oggi con **un solo sviluppatore e un budget piccolo**:

```
Audio chiamata (SIP/WebRTC/Twilio Media Streams)
        │  PCM 16 kHz, mono o due canali separati
        ▼
WhisperLiveKit  ──► trascrizione + "chi parla" + timestamp
        │  WebSocket (testo incrementale)
        ▼
Motore suggerimenti (tuo, ~500 righe)
   ├─ retrieval sulla knowledge base (embedding + top-5)
   ├─ prompt: trascrizione + policy + scheda cliente CRM
   └─ LLM → {testo suggerito, azione, confidenza}
        │  WebSocket
        ▼
Pannello agente (Next.js/React) ──► note automatiche + ticket
```

Comandi per validare in mezz'ora che l'ASR regge l'italiano:

```bash
pip install whisperlivekit
wlk --model large-v3 --language it
# apri http://localhost:8000 e parla
```

Per il batch (registrazioni, knowledge base, QA):

```bash
docker run -d -p 8000:8000 -e WHISPER_MODEL=large-v3 hwdsl2/whisper-server:latest-cuda
```

---

## 3. Cosa devi scrivere tu (e nessun repo ti regala)

1. **Ingresso audio dal centralino.** È il 40% dell'effort: codec (G.711/Opus),
   WebSocket, barge-in, riconnessione, echo cancellation. `hap-voice` è il
   riferimento più chiaro.
2. **Il motore di suggerimento.** Nessun progetto open source lo fa bene per il
   *tuo* dominio: serve il tuo prompt, le tue policy, il tuo KB.
3. **La UI dell'agente.** Deve stare sopra il CRM e non rubare focus: 3 righe di
   testo grande, non un chatbot.
4. **La governance**: redazione PII, retention, audit log, consenso.

---

## 4. Licenze — leggile prima

- **MIT / Apache 2.0** (WhisperLive, RealtimeSTT, ScribeCrate, backchannel):
  puoi usarlo in un prodotto commerciale chiuso.
- **MPL 2.0** (Aavaaz): modifiche ai suoi file vanno ripubblicate, il resto no.
- **AGPL v3** (zabt.ai): se lo offri come servizio in rete, devi rilasciare il
  sorgente delle modifiche. Per uso interno va bene.
- I **modelli** hanno licenze separate dai repo (Whisper MIT, pyannote a
  condizioni proprie, Sortformer NVIDIA). Verifica prima di andare in produzione:
  il README di RealtimeSTT lo dice esplicitamente.

---

## 5. Fonti

- <https://github.com/QuentinFuxa/WhisperLiveKit>
- <https://github.com/collabora/WhisperLive>
- <https://github.com/KoljaB/RealtimeSTT>
- <https://github.com/hwdsl2/scribecrate>
- <https://github.com/rb5015/ConvoSeer>
- <https://github.com/talberthoule/backchannel>
- <https://github.com/afeef/zabt-ai>
- <https://github.com/eatusc-personal/hap-voice>
- <https://github.com/aws-samples/amazon-transcribe-live-call-analytics>
