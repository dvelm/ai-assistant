# Fornitori SaaS — agent assist per call center

Prezzi letti sulle pagine ufficiali dei fornitori e su due comparatori indipendenti
il **5 dicembre 2026**. Sono listini in **USD**, quasi sempre **IVA esclusa** e
spesso **con fatturazione annuale**. Dove un prezzo non è pubblicato lo dico
esplicitamente: significa che serve un preventivo, non che sia gratis.

---

## 1. Prima di guardare i prezzi: come viene fatturata l'AI

I fornitori usano cinque unità di misura diverse, e il numero più basso in
vetrina raramente è il più economico per il tuo volume:

| Unità | Chi la usa | Rischio |
|---|---|---|
| **Postazione (seat)** | Five9, Genesys, NICE, Talkdesk, Aircall, Dialpad | Paghi anche agenti che fanno poche chiamate |
| **Minuto / secondo** | Amazon Connect, Google CCAI, Retell, Balto (Togo) | Esplode con chiamate lunghe o lunghe attese |
| **Conversazione risolta** | Zendesk | Conveniente solo se l'AI chiude davvero i ticket |
| **Crediti / unità** | Genesys (Experience Units), Dialpad (AI Agent Credits) | Prezzo unitario non pubblicato: non puoi stimarlo |
| **Preventivo** | Cresta, Balto, Talkdesk AI, Five9 Enterprise | Costo di trattativa, non di listino |

Regola pratica: **chiedi sempre il prezzo dell'unità AI** (quanto costa un'Experience
Unit, un AI Agent Credit, una sessione). Cinque dei quindici confrontati non
pubblicano alcun prezzo.

---

## 2. Tabella comparativa

| Fornitore | Cosa vede l'agente durante la chiamata | Prezzo pubblicato | Come è fatturata l'AI |
|---|---|---|---|
| **Google Cloud CCAI — Agent Assist** | Trascrizione in tempo reale, riassunto, Knowledge Assist, sentiment, AI Coach (enterprise) | **Voice Standard $0,03/min**, **Voice Enterprise $0,05/min**, solo summarization $0,02/min; Chat Standard $0,002/richiesta | A consumo, al minuto di conversazione |
| **Amazon Connect** | Trascrizione live, assistenza real-time, riassunto post-chiamata inclusi nel canale | **$0,038/min voce**, $0,010/chat, $0,014/SMS + telefonia | A consumo, nessuna licenza per postazione |
| **Five9** | AI Summaries, Live Transcription, AI Insights, **AI Agent Assist**, AI Knowledge | **Digital $119/postazione/mese**, **Core $159/postazione/mese** | 3.000 minuti AI inclusi per postazione, poi consumo |
| **Genesys Cloud CX** | **Agent Copilot**: knowledge, next step, traduzione, riassunti | **$75 / $115 / $155 / $240 per utente/mese** (CX1→CX4, annuale) | Experience Units: 250/mese per organizzazione + 30 per agente nella CX4; prezzo unitario non pubblicato |
| **NICE CXone** | Suite con trascrizione, coaching, automazioni | **$110–$209 per agente/mese**; Ultimate **$249 + $0,25/sessione** | Alcune funzioni AI sono add-on o a consumo |
| **Talkdesk Copilot** | Next best actions, knowledge retrieval generativo, smart scripts, trascrizione, riassunto + disposition | **$85–$225 per utente/mese** (edizioni) | Prodotti AI senza prezzo pubblicato |
| **Cisco Webex Contact Center** | AI Assistant: real-time transcripts, Real-Time Assist, next best action | Non pubblicato sulla pagina letta | Bundled/licenza da verificare col sales |
| **IBM watsonx Orchestrate — Agent Assist** | Guida real-time dentro l'Agent Workspace: intent detection, trigger di processo, next-best-action | Incluso in watsonx Orchestrate, **prezzo non pubblicato** | Incluso nella licenza della piattaforma |
| **Cresta** | Agent assist avanzato, coaching, automatic QA | **Preventivo** | Seat + piattaforma; rollout tipicamente ~3 mesi |
| **Balto** | Guida real-time sugli script, alert di compliance | **Preventivo** (una sola edizione, per seat; agente "Togo" a minuto) | Per postazione |
| **Aircall** | Trascrizione, sentiment, **AI Assist Pro real-time** | **$30/licenza/mese** (annuale) + **$49/postazione** per AI Assist Pro; voice agent $0,29/min | Add-on per postazione |
| **Dialpad** | Trascrizioni e recap su tutti i piani, **Live Coach** da Advanced | Contact center **$89–$149/utente/mese** | Pool di AI Agent Credits, addebito solo quando l'AI fa un'azione |
| **Zendesk** | Copilot su ticket e voce | Suite Team **$55**, Suite Professional **$115** per agente/mese (annuale) | Per risoluzione automatizzata: 5–10 incluse, poi $1,50–2,00 |
| **Retell AI** | Agente vocale autonomo (non assist) | **$0,07–$0,31/min**, 20 chiamate concorrenti incluse | Al minuto + $8/mese per concorrenza extra |

---

## 3. Cosa cambia davvero tra loro

**Google CCAI Agent Assist** è l'unico grande nome con un prezzo *a minuto*
pubblicato e comprensibile: 3 centesimi al minuto per trascrizione + knowledge
assist + sentiment + riassunto. Su 7.500 minuti/mese sono **$225** — un ordine di
grandezza sotto qualsiasi licenza per postazione. Il costo vero è l'integrazione:
serve il flusso audio del centralino verso Google (partner telephony o SIP),
una knowledge base caricata, e lavoro su Dialogflow CX. Non è "accendi e usa".

Sull'italiano: la matrice linguistica ufficiale (verificata il 5 dicembre 2026) dà
la spunta all'italiano su **tutte e 11 le funzioni** di Agent Assist — risposta
rapida, trascrizione, riassunto con sezioni personalizzate, knowledge generativa,
FAQ assist, sentiment, suggerimento articoli, build-your-own, AI coach, companion
agent. Non è quindi il punto debole che ci si aspetta.

**Amazon Connect** ha lo stesso modello ($0,038/min con l'assistenza real-time
inclusa) ma ti chiede di **spostare le telefonate su AWS**. Se sei già su AWS e
accetti il cambio di centralino, è l'opzione più lineare: c'è anche una soluzione
sample completa (Live Call Analytics + Agent Assist) da cui partire.

**Five9 e Genesys** vendono il *contact center intero* con l'AI dentro. Ha senso
solo se stai comunque scegliendo una nuova piattaforma: a $159/postazione per 10
agenti sono **$19.080/anno** e quasi tutto il valore è nel centralino, non
nell'assist. Attenzione al **numero minimo di postazioni** contrattuale (alcuni
comparatori parlano di 50): con 10 agenti il listino potrebbe non essere
applicabile e il conto cambierebbe.

**Cresta e Balto** sono i due specialisti puri di agent assist: coaching in tempo
reale, script dinamici, alert. Nessuno dei due pubblica un prezzo — aspettati
trattativa, contratto annuale e un progetto di 1–3 mesi. **Balto** dichiara nel
suo FAQ che sotto i **10 operatori** non è la scelta migliore, che funziona solo
con centralini softphone (non è un centralino) e che l'integrazione tipica è di
~45 giorni: con un team piccolo è un no, non un forse. Sono la scelta quando il
problema è *qualità della conversazione* su centinaia di agenti, non quando devi
solo prendere appunti.

**IBM Agent Assist** esiste, ma **non come repository open source**: è una funzione
di **watsonx Orchestrate** (GA annunciata il 18 giugno 2026), inclusa nella
piattaforma senza acquisti aggiuntivi, con integrazione nativa in **Genesys
Cloud** e supporto voce + chat. Ha senso solo se sei già nell'ecosistema IBM; il
prezzo va chiesto insieme a quello di Orchestrate.

**Talkdesk Copilot** ha la feature list più vicina a quello che hai descritto
(next best action + knowledge generativo + smart script + disposition automatica),
ma il prezzo dell'AI non è pubblico: è incluso/spalmato nelle edizioni.

---

## 4. Domande da fare al sales (le 8 che cambiano il conto)

1. Quanto costa **l'unità AI** (Experience Unit, credit, sessione) e quanti
   minuti/sessioni consuma una chiamata tipo?
2. Cosa succede **oltre la soglia inclusa**: si blocca, si degrada, o continua a
   tariffa piena senza avvisarmi?
3. L'AI è **inclusa nel seat** o è un add-on per postazione?
4. C'è un **minimo di postazioni** contrattuale?
5. Quanto costa **l'implementazione** (PS, setup, integrazione CRM) e in quante
   settimane?
6. L'audio passa da **voi o dal mio centralino**? Serve un trunk SIP dedicato?
7. Dove finiscono i dati, per quanto li tenete, e **posso disattivare la
   retention**? (vedi GDPR in `README.md`)
8. Posso **provare 30 giorni con le mie 20 chiamate reali** prima di firmare?

---

## 5. Fonti

- Five9 — <https://www.five9.com/pricing>
- Google Cloud Agent Assist — <https://cloud.google.com/agent-assist/pricing>
- Amazon Connect — <https://aws.amazon.com/connect/pricing/>
- Genesys / NICE / Talkdesk / Dialpad / Zendesk / Retell / PolyAI — confronto con
  prezzi letti il 15 e 27 novembre 2026 su <https://telvana.com/guides/ai-call-center-software>
- Talkdesk Copilot — <https://www.talkdesk.com/cloud-contact-center/omnichannel-engagement/copilot>
- Cisco AI Assistant for Webex CC — <https://help.webex.com/en-us/article/nvvv1zb/>
- Capacità e prezzi add-on — <https://www.stork.ai/blog/best-ai-call-center-software-2026>
- Elenco soluzioni contact center AI — <https://www.retellai.com/blog/best-contact-center-ai-solutions>
- Google — matrice linguistica Agent Assist — <https://docs.cloud.google.com/gemini-enterprise-cx/agent-assist/languages>
- Balto — FAQ (limite 10 operatori, solo softphone) — <https://www.balto.ai/faq/>
- IBM — Agent Assist in watsonx Orchestrate — <https://www.ibm.com/new/announcements/introducing-agent-assist-in-watsonx-orchestrate-to-transform-contact-center-performance>
