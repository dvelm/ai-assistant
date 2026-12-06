# Documentazione locale — come funziona

Questa cartella è la **knowledge base** del copilota. Ogni file qui dentro viene
letto in locale, diviso in passaggi e usato come fonte primaria quando arriva un
suggerimento.

## Formati supportati

| Estensione | Note |
|---|---|
| `.md`, `.markdown` | il modo migliore: titoli e paragrafi restano leggibili |
| `.txt`, `.rst` | testo semplice |
| `.html`, `.htm` | si estrae il testo, script e stili vengono ignorati |
| `.pdf` | serve `pypdf` (incluso in `requirements.txt`); pagine scansionate senza testo non funzionano |

Le sottocartelle sono incluse. I file che iniziano con `.` o `~$` vengono ignorati.

## Consigli pratici

- Un file = un argomento (rimborsi, spedizioni, garanzia, procedura resi).
- Metti la regola **esplicita** e i numeri: "rimborso entro 14 giorni lavorativi".
- Non incollare FAQ generiche: il valore è sapere *cosa fare*, non ripetere la homepage.
- Se un documento è riservato, non metterlo qui: finisce nel prompt dell'LLM.

## Dove sta la cartella

Default: `ai-assistant/app/docs`. Si può cambiare da **Impostazioni → Documenti**
(percorso assoluto o relativo alla cartella dell'app). Dopo una modifica premi
**Reindicizza**.

## Privacy

L'indicizzazione è locale e non chiama nessuna API. Il testo dei passaggi scelti
viene inviato al provider LLM configurato **solo quando** viene generato un
suggerimento, come parte del prompt. Se usi Ollama/llama.cpp in locale, non esce
niente dal PC.
