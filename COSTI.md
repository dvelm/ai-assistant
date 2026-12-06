# Costi — modello completo con numeri verificati

Tutti i prezzi sono stati letti dalle pagine ufficiali il **5 dicembre 2026**.
Sono in **USD**, **IVA esclusa**, spesso con **fatturazione annuale**. Le
conversioni in euro nel testo sono indicative (cambio ~1,08) e servono solo a
dare l'ordine di grandezza: rifai il conto al cambio del giorno.

---

## 1. Costo unitario dei componenti

### Trascrizione in tempo reale (il costo dominante)

| Servizio | Prezzo | Note |
|---|---|---|
| **Deepgram Nova-3 streaming** | **$0,0048/min** pay-as-you-go (= **$0,29/h**); listino $0,0077/min ($0,46/h) | +$0,0020/min diarizzazione, +$0,0013/min keyterm. Piano Growth da $4.000/anno di crediti prepagati, ~15–20% in meno. $200 di credito gratuito |
| **AssemblyAI Realtime** (notetaker/agent assist) | **$0,30/h** | +$0,12/h diarizzazione, +$0,12/h redazione PII, +$0,10/h Voice Focus. $50 di credito |
| **AssemblyAI Realtime-Agent** | $0,45/h | Per agenti vocali autonomi |
| **Google Speech-to-Text V2** streaming | $0,016/min ($0,96/h) sui primi 500.000 min/mese | Netto salto di prezzo rispetto a Deepgram/AssemblyAI |
| **Self-hosted (Whisper)** | **€0 di licenza** | Paghi solo la GPU (vedi sotto) |

**Il numero da ricordare:** con Deepgram + diarizzazione sei a **$0,0068/min**,
cioè **€0,0063/min**. Una chiamata da 5 minuti costa **3,4 centesimi**.

### LLM (il secondo costo)

Listino OpenAI, per 1M di token (letto il 5/12/2026):

| Fascia | Modello | Input | Output |
|---|---|---|---|
| Compatto | `gpt-6-luna` (piano Flex) | $0,05 | $0,25 |
| Medio | `gpt-6.1-terra` (Flex) | $0,50 | $2,50 |
| Flagship | `gpt-6.1-sol` / `gpt-6.2-sol` | $2,00 | $10,00 |

Con il **prompt caching** l'input ripetuto (system prompt + knowledge base)
scende a ~10% del prezzo: su un agent assist, dove lo stesso preambolo viene
rimandato a ogni richiesta, questo taglia il conto dell'input di circa il 70–90%.

### GPU, se vai self-hosted

| Opzione | Prezzo |
|---|---|
| RunPod Secure Cloud A100 PCIe | **$2,09/h** (billed per secondo) |
| RunPod Secure Cloud H100 PCIe | $2,89/h |
| RunPod Secure Cloud H100 SXM | $4,39/h |
| GPU consumer in casa (RTX 4090 o simile) | ~€1.800–2.500 **una tantum** (stima indicativa, verifica il prezzo del giorno) |

Un server in casa ammortizzato su 36 mesi costa **~€70/mese**. Lo stesso lavoro
in cloud a $2,09/h per 12 ore al giorno per 22 giorni costa **$552/mese**: il
cloud conviene solo per picchi, non per un turno di call center.

---

## 2. Scenario A — 10 agenti, 1.500 chiamate/mese, 5 minuti di media

Volume: **7.500 minuti al mese** (125 ore di audio).

| Opzione | Costo mensile | Costo annuo | Cosa manca |
|---|---|---|---|
| **Five9 Core** (10 postazioni) | $1.590 | **$19.080** | Nulla: centralino + AI incluse (30.000 min AI/mese coprono il volume) |
| **Genesys Cloud CX2** (10 utenti) | $1.150 | $13.800 | Le unità AI possono finire prima del previsto |
| **Google Agent Assist** Voice Standard | **$225** | $2.700 | 3–6 settimane di integrazione SIP/telefonia + knowledge base |
| **Deepgram + LLM tuo** | **~$177** | ~$2.124 | Tutto lo sviluppo (UI, RAG, ticket) |
| **Self-hosted completo** | **~€85–210** | €1.000–2.500 | Server, sviluppo, manutenzione |

Composizione dei $177 dell'opzione "componenti":

```
7.500 min × $0,0068/min (Deepgram + diarizzazione)   = $51
45M token input × $2,00/1M  + 3,6M output × $10/1M   = $126
                                              totale  = $177/mese
```

(45M token = 1.500 chiamate × 12 richieste × 2.500 token di contesto. Con un
modello compatto gli stessi token costano **$3 al mese**: la scelta del modello
sposta il conto da $3 a $126, ed è la leva più grossa che hai.)

**Conclusione onesta:** a 10 agenti la differenza tra "tutto incluso" ($1.590) e
"layer AI" ($225) è **7x**, ma non stai comprando la stessa cosa. Five9 ti dà
telefonia, IVR, registrazione, WFM. Google ti dà solo il copilota, e devi
collegarlo al centralino che hai già.

---

## 3. Scenario B — 50 agenti, 7.500 chiamate/mese, 5 minuti di media

Volume: **37.500 minuti al mese**.

| Opzione | Costo mensile | Costo annuo |
|---|---|---|
| Five9 Core (50 postazioni) | $7.950 | **$95.400** |
| NICE CXone (50 agenti, fascia bassa $110) | $5.500 | $66.000 |
| Amazon Connect (37.500 min × $0,038) | $1.425 | $17.100 |
| **Google Agent Assist** (37.500 × $0,03) | **$1.125** | **$13.500** |
| Deepgram + LLM flagship | ~$885 | ~$10.620 |
| Self-hosted (1 GPU ammortizzata + LLM) | ~€115–720 | €1.400–8.600 |

Qui il rapporto si allarga a **8–9x**. Ed è il punto in cui il self-hosted
comincia ad avere senso anche economicamente: il costo marginale per chiamata
tende a zero, il costo fisso è già pagato.

---

## 4. Dove sta il pareggio (break-even)

**ASR in API vs GPU di proprietà.** Una GPU da €2.500 ammortizzata su 36 mesi
costa €69/mese. Deepgram con diarizzazione costa €0,0063/min. Il pareggio è a
**~11.000 minuti/mese** (~22.000 chiamate/anno da 5 minuti). Sotto quella soglia
l'API è più economica; sopra, la GPU. Se la GPU ce l'hai già, è gratis da subito.

**Self-hosted vs piattaforma SaaS.** Non c'è un vero pareggio: il self-hosted
*non sostituisce* il centralino. Il confronto corretto è con il **layer**
(Google Agent Assist), e lì vince solo se il volume è alto o se i dati non
possono uscire.

**Costo di sviluppo (stima, non preventivo).** Un prototipo che funziona su
chiamate reali: **4–8 settimane** di un full-stack. In Italia, tra €8.000 e
€20.000 una tantum, più 15–20%/anno di manutenzione. Va messo nel conto del primo
anno: senza quello, il self-hosted sembra gratis e non lo è.

---

## 5. Costi che nessuno mette nel preventivo

1. **Telefonia.** Amazon Connect è $0,038/min *più* la voce: AWS stessa indica
   ~$0,0022/min di telefonia. Un numero verde o un trunk SIP del carrier sono a
   parte.
2. **Implementazione.** Professional services: tipicamente 10–30% del primo anno
   sui contratti enterprise. Chiedi sempre se è incluso.
3. **Integrazione CRM.** 2–6 settimane di lavoro, e va rifatta a ogni cambio di
   CRM.
4. **Knowledge base.** 200 articoli puliti e aggiornati sono **40–120 ore** di
   lavoro umano. Senza KB, il RAG risponde a caso: è il costo che fa fallire i
   progetti.
5. **Doppio ascolto di validazione.** 2 settimane in cui qualcuno confronta i
   suggerimenti con la chiamata reale. Serve, e nessuno lo pianifica.
6. **Storage e retention.** Minimo, ma cresce: 37.500 min/mese di audio
   compresso sono decine di GB all'anno.
7. **Formazione e resistenza.** 2 ore di training e un mese di "non mi fido del
   suggerimento". Prevedi un periodo con suggerimenti visibili solo al
   supervisore.
8. **Refresh hardware.** Se compri GPU, altri €2.000–3.000 ogni 3–4 anni.

---

## 6. Le tre domande che ti fanno risparmiare

1. **"Quanto costa una chiamata, non un minuto?"** Chiedi al fornitore di
   calcolare il costo su una tua chiamata tipo (5 minuti, 2 trasferimenti, 1
   escalation). Il listino non lo dice.
2. **"Cosa succede al minuto 3.001?"** (o all'unità oltre la soglia inclusa).
   Se la risposta è "continua a tariffa piena senza avvisare", metti in conto il
   doppio del previsto nel mese di picco.
3. **"Posso pagare a consumo invece che a postazione?"** Se metà dei tuoi agenti
   fa 20 chiamate al giorno e metà ne fa 3, le licenze per postazione ti
   stanno truffando.

---

## 7. Formula per il tuo caso

```
costo_mese ≈
   chiamate_mese × minuti_medi × prezzo_minuto_ASR
 + chiamate_mese × richieste_LLM_per_chiamata
   × (token_input × prezzo_input + token_output × prezzo_output)
 + (postazioni × prezzo_postazione)        [solo se scegli un seat]
 + quota_fissa_fornitore                    [se c'è un minimo contrattuale]
```

Con i numeri di oggi, un agent assist "fatto in casa" con API costa
**€0,10–0,20 per chiamata** da 5 minuti. Qualsiasi preventivo sopra €1,00 per
chiamata sta vendendo soprattutto piattaforma, supervisione e compliance: non è
necessariamente sbagliato, ma devi sapere cosa stai comprando.

---

## 8. Fonti dei prezzi

- Deepgram — <https://deepgram.com/pricing>
- AssemblyAI — <https://www.assemblyai.com/pricing> e <https://www.assemblyai.com/blog/speech-to-text-api-pricing>
- Google Agent Assist — <https://cloud.google.com/agent-assist/pricing>
- Google Speech-to-Text (tabella comparativa) — <https://www.assemblyai.com/blog/speech-to-text-api-pricing>
- OpenAI — <https://platform.openai.com/docs/pricing>
- RunPod — <https://www.runpod.io/pricing>
- Amazon Connect — <https://aws.amazon.com/connect/pricing/>
- Five9 — <https://www.five9.com/pricing>
- Genesys, NICE, Talkdesk, Dialpad, Balto, Cresta — <https://telvana.com/guides/ai-call-center-software>
