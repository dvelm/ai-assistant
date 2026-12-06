# Assistenza AI per call center — cosa usare e quanto costa

> **App inclusa e funzionante.** La cartella [`app/`](app/) contiene il copilota locale: audio → trascrizione in streaming (canali separati operatore/cliente) → suggerimenti con documentazione aziendale, ricerca web Tavily→Brave e verifica delle fonti, con registrazione WAV continua e log JSONL/Markdown per ogni chiamata. Avvio: `cd app && python run.py`. Guida in
[`app/GUIDA_RAPIDA.md`](app/GUIDA_RAPIDA.md), novità in [`CHANGELOG.md`](CHANGELOG.md).

Ricerca fatta il **5 dicembre 2026** su pagine prezzi ufficiali, documentazione
dei prodotti e repository GitHub. Nessun prezzo qui dentro viene da un blog di
terze parti quando esiste la pagina del fornitore.

Documenti collegati:

| File | Cosa contiene |
|---|---|
| [`FORNITORI.md`](FORNITORI.md) | I prodotti pronti, con prezzi e cosa vede l'agente |
| [`OPEN-SOURCE.md`](OPEN-SOURCE.md) | I repository da usare, licenze e stack minimo |
| [`ARCHITETTURA.md`](ARCHITETTURA.md) | Come si costruisce: flusso audio, latenze, prompt, dati |
| [`COSTI.md`](COSTI.md) | Modello di costo, scenari a 10 e 50 agenti, costi nascosti |
| [`FONTI.md`](FONTI.md) | Elenco delle fonti lette |
| `research/` | Testo completo di ogni pagina scaricata |
| **[`app/`](app/README.md)** | **L'app funzionante**: trascrizione streaming + suggerimenti LLM, in locale |

> L'app in `app/` implementa il nucleo dei punti 1–4 di questa ricerca: audio → VAD →
> trascrizione → LLM → schermo. È il pezzo che i preventivi non ti fanno provare.

---

## 1. Il requisito, tradotto in pezzi

Quello che hai descritto — *l'agente ascolta, prende nota di tutto, e dice cosa
rispondere e cosa fare a chi è al telefono* — è un problema composto da sei pezzi.
Nessun prodotto è il migliore su tutti e sei, ed è per questo che i preventivi
sembrano incomparabili.

| # | Pezzo | Cosa deve fare | Prodotto pronto | Open source |
|---|---|---|---|---|
| 1 | **Ingresso audio** | Prendere la voce di entrambi i parlanti dal centralino (SIP/WebRTC) o dal PC dell'agente | incluso nella piattaforma | `hap-voice`, Twilio Media Streams |
| 2 | **Trascrizione live** | Testo entro ~1 s, con "chi parla" | Google CCAI, Five9, Talkdesk | **WhisperLiveKit**, WhisperLive, Aavaaz |
| 3 | **Comprensione** | Estrarre intento, entità (ordine, IBAN, pratica), sentiment | incluso | ConvoSeer (RAG) |
| 4 | **Suggerimento** | Dire *cosa dire* e *cosa fare*, citando la fonte | Cresta, Balto, Talkdesk Copilot, Google Knowledge Assist | da scrivere (200–500 righe) |
| 5 | **Note automatiche** | Compilare campi ticket, riassunto a fine chiamata, disposition | AI Summaries di Five9/Genesys/Talkdesk | zabt.ai, ScribeCrate |
| 6 | **Governance** | Redazione PII, retention, audit, informativa | contrattuale (DPA) | da scrivere |

Il pezzo **4** è quello che ti interessa davvero, ed è l'unico che nessuno ti
regala: dipende dalle tue policy, dal tuo listino, dal tuo CRM.

---

## 2. Le due strade

### A. Comprare una piattaforma già integrata

Five9, Genesys, NICE, Talkdesk ti danno tutto: telefonia, IVR, trascrizione,
copilota, riassunti. Costo tipico **$75–$240 per postazione al mese**, più
consumo AI oltre le soglie incluse. Vantaggio: funziona in settimane. Svantaggio:
paghi il centralino anche quando ti serve solo il copilota, e i dati stanno in
cloud.

### B. Comprare solo il "livello AI" o costruirlo

- **Solo livello AI:** Google CCAI Agent Assist a **$0,03/min** (trascrizione +
  knowledge assist + sentiment + riassunto). È l'unico grande fornitore con un
  prezzo a minuto pubblicato e comprensibile. Amazon Connect fa lo stesso a
  $0,038/min ma ti chiede di spostare le telefonate su AWS.
- **Costruito:** Whisper (o Deepgram/AssemblyAI) + retrieval sulla knowledge base
  + LLM + un pannello. Costo variabile **€0,10–0,20 per chiamata** da 5 minuti,
  più lo sviluppo.

---

## 3. Quanto costa, in tre righe

Su **10 agenti / 1.500 chiamate al mese** (7.500 minuti):

| | Mensile | Annuale |
|---|---|---|
| Piattaforma completa (Five9 Core) | $1.590 | $19.080 |
| Layer Google Agent Assist | $225 | $2.700 |
| Deepgram + LLM tuo | ~$177 | ~$2.124 |
| Self-hosted su GPU propria | ~€85–210 | €1.000–2.500 |

Su **50 agenti / 7.500 chiamate al mese** il divario si allarga a 8–9x
($95.400/anno contro $13.500). Il dettaglio, con le formule e i costi nascosti,
è in [`COSTI.md`](COSTI.md).

---

## 4. Cosa sceglierei, per situazione

| Sei in questa situazione | Vai su | Perché |
|---|---|---|
| Hai già un centralino che non vuoi cambiare, ≤ 30 agenti | **Google CCAI Agent Assist** ($0,03/min) | Prezzo lineare, nessuna licenza per postazione; paghi l'integrazione una volta |
| Sei già su AWS e accetti di spostare le telefonate | **Amazon Connect + LCA sample** | $0,038/min tutto incluso, progetto sample distribuibile |
| Devi cambiare centralino comunque | Five9 / Genesys / NICE | A quel punto l'AI è un bonus dentro il prezzo |
| Hai un dev interno e dati che non possono uscire | **WhisperLiveKit + LLM on-prem** | Costo marginale ~0, controllo totale |
| Il problema è qualità della conversazione su 100+ agenti | **Cresta / Balto** (preventivo) | Coaching, non solo trascrizione |
| Vuoi solo togliere il lavoro di note e riassunti | AI Summaries della piattaforma che hai già | ROI immediato, zero integrazione |

**Sconsiglio** di partire dal self-hosted completo se non hai già un dev che
possa dedicarci un mese: il 40% dell'effort è far entrare l'audio dal centralino,
e quella parte non è divertente.

---

## 5. Cosa guardare in una demo (i 4 test che smascherano i prodotti)

1. **Fai una domanda fuori dal copione.** Un prodotto che risponde solo sulle
   FAQ precaricate è un motore di ricerca, non un copilota.
2. **Chiedi la latenza p95, non la media.** Sopra 2 secondi l'agente smette di
   guardare il pannello. AssemblyAI dichiara 307 ms come mediana per la
   trascrizione finale: quello è il riferimento tecnico della categoria.
3. **Verifica la citazione.** Il suggerimento deve mostrare *da quale articolo*
   viene. Senza fonte, non è verificabile e l'agente non si fiderà.
4. **Guarda cosa succede quando l'italiano è dialettale** o c'è rumore di
   fondo. È lì che i modelli generici crollano, e serve il keyterm prompting
   (nomi prodotto, codici pratica).

---

## 6. GDPR e AI Act — i quattro punti che contano

Non è consulenza legale: è la lista delle cose che vanno chiuse prima di
registrare la prima chiamata.

1. **Base giuridica.** Registrare non richiede sempre il consenso: può bastare
   l'interesse legittimo o un obbligo legale, ma va documentato (art. 6 GDPR).
2. **Informativa prima dell'inizio.** Il cliente deve sentire, *prima* che la
   registrazione parta, che la chiamata è registrata/trascritta: finalità,
   destinatari, periodo di conservazione, diritti (art. 13). Un avviso dopo la
   registrazione non è un avviso.
3. **Responsabile del trattamento.** Se l'AI è un fornitore esterno serve un
   **DPA** con sub-responsabili, luogo del trattamento e cosa succede alla fine
   del contratto. Se costruisci in casa, il DPA non serve ma la responsabilità
   resta tua.
4. **AI Act, art. 50(1).** L'obbligo di dichiarare che si sta parlando con un'AI
   vale per i sistemi che interagiscono *direttamente* con le persone. Un
   copilota che suggerisce all'operatore umano non ci rientra; un voicebot che
   risponde al cliente sì. Se in futuro aggiungi l'agente vocale autonomo, cambia
   il regime.

In più, per l'Italia: **redazione delle PII** prima di mandare il testo a un LLM
esterno (Deepgram e AssemblyAI la vendono come add-on da $0,12/h), retention
esplicita per tipo di dato, e log di accesso alle registrazioni.

---

## 7. Prova di fattibilità in 2 settimane (quello che farei io)

| Giorno | Cosa | Output |
|---|---|---|
| 1–2 | 20 chiamate reali registrate con consenso, trascritte in batch con ScribeCrate/`faster-whisper` | Corpus di test + lista dei termini di dominio |
| 3–5 | Knowledge base: 100–200 articoli/policy in Markdown, embeddati in pgvector | Retrieval che risponde su 20 domande tipo |
| 6–8 | Streaming live su 5 chiamate con Deepgram (o WhisperLiveKit) | Latenza misurata, tasso di errori sull'italiano |
| 9–10 | Prompt + schema di output `{cosa_dire, cosa_fare, fonte, confidenza}` | 30 suggerimenti valutati a mano da un operatore |
| 11–12 | Pannello minimo (WebSocket + lista) e misura delle accettazioni | Decisione go/no-go con numeri, non con impressioni |

Costo della PoC: **$50–150** di API e due settimane di una persona. È l'unico
modo per sapere se il tuo audio, il tuo italiano e la tua knowledge base reggono
prima di firmare un contratto annuale.

I giorni 6–12 (streaming + prompt + pannello) sono già implementati in
[`app/`](app/README.md): quello che manca alla PoC completa sono le 20 chiamate
reali e la knowledge base.

---

## 8. Metriche da mettere nel contratto (o nel cruscotto)

- **Latenza p95** dall'ultima parola del cliente al suggerimento a schermo.
- **Tasso di accettazione** dei suggerimenti (quanti l'agente usa davvero).
- **AHT** (tempo medio di gestione) prima/dopo, non dichiarato dal fornitore.
- **Tasso di allucinazione**: suggerimenti senza fonte valida, campionati a mano.
- **Copertura**: % di chiamate in cui il sistema ha prodotto almeno un
  suggerimento utile.
- **Costo per chiamata contattata**, non per minuto.

Se un fornitore non ti dà questi numeri su un test con le *tue* chiamate, il
prezzo è l'unica cosa che stai confrontando — e non basta.
