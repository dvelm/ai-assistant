# Fonti consultate

Tutte lette il **5 dicembre 2026**. Il testo completo di ogni pagina è in
`research/<dominio>_<slug>/best_content.txt`.

## Pagine prezzi dei fornitori

| Fonte | URL | Esito |
|---|---|---|
| Deepgram | <https://deepgram.com/pricing> | ok |
| AssemblyAI | <https://www.assemblyai.com/pricing> | ok |
| AssemblyAI — guida ai prezzi STT | <https://www.assemblyai.com/blog/speech-to-text-api-pricing> | ok |
| AssemblyAI — agent assist | <https://www.assemblyai.com/solutions/voice-agents-agent-assist> | ok |
| Google Cloud Agent Assist | <https://cloud.google.com/agent-assist/pricing> | ok |
| Five9 | <https://www.five9.com/pricing> | ok |
| Amazon Connect | <https://aws.amazon.com/connect/pricing/> | ok |
| OpenAI | <https://platform.openai.com/docs/pricing> | ok (via browser) |
| RunPod | <https://www.runpod.io/pricing> | ok |

## Documentazione di prodotto

| Fonte | URL | Esito |
|---|---|---|
| Google CCAI — Agent Assist | <https://docs.cloud.google.com/contact-center/ccai-platform/docs/agent-assist> | ok |
| Talkdesk Copilot | <https://www.talkdesk.com/cloud-contact-center/omnichannel-engagement/copilot> | ok |
| Cisco AI Assistant per Webex CC | <https://help.webex.com/en-us/article/nvvv1zb/> | ok (via proxy) |
| Capacity | <http://capacity.com/transcription/> | ok |
| Codd Call Assistant | <https://www.codd.ai/callassistant> | ok |

## Comparatori indipendenti (usati solo per i fornitori senza listino)

| Fonte | URL | Esito |
|---|---|---|
| Telvana — 15 vendor confrontati | <https://telvana.com/guides/ai-call-center-software> | ok |
| Retell — 9 soluzioni contact center | <https://www.retellai.com/blog/best-contact-center-ai-solutions> | ok |
| Stork — 16 piattaforme | <https://www.stork.ai/blog/best-ai-call-center-software-2026> | ok |
| Hokai — 10 tool agent assist | <https://hokai.io/guides/best-ai-agent-assist-tools-2026> | **bloccata** dal filtro Bitdefender: non citata |

## Repository open source

| Fonte | URL | Esito |
|---|---|---|
| WhisperLiveKit | <https://github.com/QuentinFuxa/WhisperLiveKit> | ok |
| WhisperLive | <https://github.com/collabora/WhisperLive> | ok |
| Aavaaz (annuncio) | <https://www.collabora.com/news-and-blog/news-and-events/introducing-aavaaz-self-hosted-production-ready-transcription-with-whisper.html> | ok |
| RealtimeSTT | <https://github.com/KoljaB/RealtimeSTT> | ok |
| ScribeCrate | <https://github.com/hwdsl2/scribecrate> | ok |
| ConvoSeer | <https://github.com/rb5015/ConvoSeer> | ok |
| backchannel | <https://github.com/talberthoule/backchannel> | ok |
| zabt.ai | <https://github.com/afeef/zabt-ai> | ok |
| hap-voice | <https://github.com/eatusc-personal/hap-voice> | ok |
| AWS Live Call Analytics + Agent Assist | <https://github.com/aws-samples/amazon-transcribe-live-call-analytics> | ok |

## Compliance

| Fonte | URL | Esito |
|---|---|---|
| GDPR e registrazione chiamate (art. 6, 13, AI Act art. 50) | <https://kallina.info/en/guides/gdpr-call-recording> | ok |

---

## Note sulla raccolta

- Le pagine GitHub sono state lette due volte: la pagina HTML (che restituisce
  solo il chrome) e il README raw, da cui vengono licenze, stelle e funzionalità.
- I prezzi dei comparatori sono usati solo dove il fornitore non pubblica un
  listino (Cresta, Balto, Genesys unità AI). Dove esiste la pagina ufficiale, il
  numero viene da lì.
- Le cifre cambiano spesso: Deepgram mostra ancora un prezzo promozionale
  accanto al listino, e diversi fornitori hanno cambiato formula nei due mesi
  precedenti a questa ricerca. Riverifica prima di firmare.

---

## Verifiche aggiuntive (5 dicembre 2026)

Controlli fatti per confrontare le raccomandazioni con una seconda lista di
soluzioni circolata a parte.

- **Google — matrice linguistica Agent Assist** —
  <https://docs.cloud.google.com/gemini-enterprise-cx/agent-assist/languages>
  L'italiano ha la spunta (`span.compare-yes`, letto nel DOM della pagina) su
  **tutte e 11 le funzioni**: risposta rapida, trascrizione, riassunto con sezioni
  personalizzate, knowledge generativa, FAQ assist, sentiment, suggerimento
  articoli, build-your-own, AI coach, agente companion.
- **Balto — FAQ** — <https://www.balto.ai/faq/> — l'azienda stessa scrive che sotto
  i **10 operatori** non è la scelta migliore, che funziona solo con centralini
  softphone (non è un centralino) e che l'integrazione tipica richiede ~45 giorni.
- **AWS Live Call Analytics — licenza** — API GitHub `/repos/.../license` +
  `LICENSE.txt`: **Apache-2.0** (GitHub la etichetta "Other/NOASSERTION" solo per
  l'header "Copyright Amazon.com").
- **IBM — Agent Assist** — <https://www.ibm.com/new/announcements/introducing-agent-assist-in-watsonx-orchestrate-to-transform-contact-center-performance>
  — GA 18 giugno 2026, incluso in **watsonx Orchestrate** senza acquisti
  aggiuntivi, integrazione nativa con Genesys Cloud, voce + chat. Nessun prezzo
  pubblicato. **Non esiste** un repository `IBM/agent-assist`: l'API GitHub
  risponde 404 e la ricerca nell'organizzazione IBM non trova nulla con quel nome.
