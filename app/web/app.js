/* Copilota Live — UI logic (vanilla JS, nessun build step) */
(() => {
  "use strict";

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

  const I18N = {
    it: {
      tagline: "assistente in tempo reale per il call center",
      audio: "Audio", engine: "Motore", settings: "Impostazioni", start: "Avvia", stop: "Ferma",
      transcript: "Trascrizione", live: "live",
      empty_transcript: "Premi Avvia e parla: la trascrizione compare qui, parola per parola.",
      segments: "turni", words: "parole", latency: "latenza",
      suggestions: "Suggerimenti",
      tab_docs: "Documenti",
      demo_mode: "Modalità demo",
      demo_hint: "Nessuna API key: i suggerimenti sono generati localmente. Aggiungi una chiave per usare un LLM.",
      add_key: "Aggiungi chiave",
      empty_suggestions: "Quando il cliente fa una domanda, qui arriva cosa dire e cosa fare.",
      ask_ph: "Chiedi tu qualcosa… (Ctrl+Spazio)",
      connecting: "connessione…", online: "online", offline: "offline",
      settings_sub: "Tutto si applica subito, niente riavvii.",
      tab_audio: "Audio", tab_model: "Modello", tab_ui: "Interfaccia",
      source: "Sorgente", src_mic: "Microfono", src_sys: "Audio di sistema", src_both: "Entrambi",
      channel_mode: "Canali con «Entrambi»", channel_split: "Separa operatore e cliente",
      channel_mix: "Mix unico", channel_hint: "Consigliato: due trascrizioni separate, microfono = operatore e audio del PC = cliente.",
      record_audio: "Registra l'audio su disco (continuo)",
      call_logs: "Salva il log della chiamata (JSONL + Markdown)",
      recordings_folder: "Cartella registrazioni", record_segment: "Durata file",
      calls_folder: "Cartella log chiamate",
      record_hint: "16 kHz mono, circa 115 MB/ora per canale. I file ruotano senza interrompere la cattura.",
      input_device: "Dispositivo di ingresso", system_device: "Audio di sistema (loopback)",
      gain: "Guadagno", vad: "Rilevamento voce", vad_sens: "Sensibilità VAD",
      end_silence: "Silenzio di fine turno", min_speech: "Parlato minimo", max_seg: "Turno massimo",
      asr_model: "Modello di trascrizione",
      model_hint: "Il primo uso scarica il modello. Ogni voce mostra il tag di prestazioni misurato su questa CPU: il modello consigliato è già il predefinito.",
      download_model: "Scarica modello",
      downloaded: "già scaricato",
      not_downloaded: "da scaricare al primo uso",
      downloading: "scarico…",
      download_started: "download avviato: la barra di stato mostra il progresso",
      recommended: "consigliato",
      gpu_hint: "La GPU può essere occupata da altri processi (es. mining): prima di passare a CUDA verifica che sia libera. In dubbio resta su CPU int8.",
      device: "Dispositivo", compute: "Precisione", language: "Lingua",
      threads: "Thread CPU", beam: "Beam finale", partial_interval: "Intervallo parziali",
      hotwords: "Termini di dominio (hotwords)",
      hotwords_hint: "Nomi prodotto, codici, sigle: migliorano la trascrizione senza fine-tuning.",
      filter_hall: "Filtra le frasi allucinate sul silenzio",
      preset: "Provider", model: "Modello",
      key_hint: "Salvata in locale in data/secrets.json. Non viene mai rimandata al browser.",
      temperature: "Temperatura", max_tokens: "Max token", trigger: "Quando suggerire",
      trig_q: "Solo quando il cliente fa una domanda", trig_e: "A ogni turno concluso",
      trig_m: "Solo su richiesta (Ctrl+Spazio)", debounce: "Attesa dopo il turno",
      ctx: "Righe di contesto", ctx_compacted: "contesto compattato", sys_prompt: "Prompt di sistema", test_llm: "Testa connessione",
      ui_lang: "Lingua interfaccia", accent: "Colore", font_scale: "Dimensione testo",
      default_device: "Predefinito di sistema", refresh_done: "Dispositivi aggiornati",
      show_partial: "Mostra il testo parziale mentre parlo",
      demo_box: "Prova senza microfono", demo_box_hint: "Riproduce un WAV di prova attraverso la pipeline completa (VAD → ASR → suggerimento).",
      restore: "Ripristina", save: "Salva",
      docs_folder: "Cartella documentazione",
      docs_hint: "Metti i file (PDF, Markdown, TXT, HTML) nella cartella: vengono letti solo in locale e usati come fonte primaria.",
      docs_enabled: "Usa la documentazione nei suggerimenti",
      docs_k: "Passaggi usati", reindex: "Reindicizza",
      web_mode: "Ricerca web", web_fallback: "Solo se i documenti non bastano",
      web_always: "Sempre, a ogni suggerimento", web_off: "Mai",
      web_hint: "Prima Tavily, poi Brave come fallback automatico.",
      web_max: "Risultati web",
      tavily_hint: "Salvata in data/secrets.json, mai rimandata al browser.",
      brave_hint: "Usata solo se Tavily fallisce o non ha chiave.",
      test_web: "Testa ricerca web",
      tab_providers: "Provider",
      providers: "Provider", models: "Modelli", active_model: "Modello attivo",
      manage: "Gestisci", add_provider: "Aggiungi provider", save_provider: "Salva provider",
      add_model: "Aggiungi modello", save_model: "Salva modello",
      protocol: "Protocollo", name: "Nome", label: "Etichetta",
      extra_headers: "Header extra (JSON)", needs_key: "Richiede una chiave API",
      reasoning_toggle: "Supporta il parametro reasoning on/off",
      free_model: "Modello gratuito", discover: "Scopri", cancel: "Annulla",
      edit: "Modifica", delete: "Elimina", test: "Testa", set_active: "Usa",
      provider_saved: "Provider salvato", model_saved: "Modello salvato",
      provider_deleted: "Provider eliminato", model_deleted: "Modello eliminato",
      discover_none: "nessun modello restituito dal provider",
      preview_badge: "anteprima", verified_badge: "verificata",
      corrected_badge: "corretta", confirmed_badge: "confermata",
      checking_sources: "verifico le fonti…",
      check_empty: "pagine non leggibili: resta la bozza",
      check_error: "verifica non riuscita",
      verified_meta: "verificata su", pages: "pagine",
      web_fast: "Risposta immediata dai frammenti, poi verifica sulle pagine",
      deep_fetch: "Scarica le pagine citate per confermare o correggere",
      deep_pages: "Pagine da verificare",
      docs_none: "nessun documento indicizzato",
      reindex_done: "Documentazione reindicizzata",
      web_ok: "ricerca web ok",
      copy: "Copia", copied: "Copiato", retry: "Rifai",
      status_pronto: "pronto", status_ascolto: "in ascolto", status_pausa: "in pausa",
      status_errore: "errore audio", status_demo: "demo", status_download: "download modello…",
      status_ready: "motore pronto",
      mic: "microfono", sys: "sistema", both: "microfono + sistema", none: "nessuna sorgente",
      demo_badge: "demo", auto_badge: "auto", manual_badge: "tu",
      saved: "Impostazioni salvate", reset: "Impostazioni ripristinate",
      key_removed: "Chiave rimossa", no_devices: "Nessun dispositivo trovato",
    },
    en: {
      tagline: "real-time assistant for your call center",
      audio: "Audio", engine: "Engine", settings: "Settings", start: "Start", stop: "Stop",
      transcript: "Transcript", live: "live",
      empty_transcript: "Press Start and speak: the transcript appears here, word by word.",
      segments: "turns", words: "words", latency: "latency",
      suggestions: "Suggestions",
      demo_mode: "Demo mode",
      demo_hint: "No API key: suggestions are generated locally. Add a key to use an LLM.",
      add_key: "Add key",
      empty_suggestions: "When the caller asks something, what to say and do shows up here.",
      ask_ph: "Ask something yourself… (Ctrl+Space)",
      connecting: "connecting…", online: "online", offline: "offline",
      settings_sub: "Changes apply immediately, no restart.",
      tab_audio: "Audio", tab_model: "Model", tab_docs: "Documents", tab_ui: "Interface",
      source: "Source", src_mic: "Microphone", src_sys: "System audio", src_both: "Both",
      channel_mode: "Channels with «Both»", channel_split: "Split operator and caller",
      channel_mix: "Single mix", channel_hint: "Recommended: two separate transcripts, microphone = operator and PC audio = caller.",
      record_audio: "Record audio to disk (continuous)",
      call_logs: "Save the call log (JSONL + Markdown)",
      recordings_folder: "Recordings folder", record_segment: "File length",
      calls_folder: "Call logs folder",
      record_hint: "16 kHz mono, about 115 MB/hour per channel. Files rotate without stopping capture.",
      input_device: "Input device", system_device: "System audio (loopback)",
      gain: "Gain", vad: "Voice detection", vad_sens: "VAD sensitivity",
      end_silence: "End-of-turn silence", min_speech: "Minimum speech", max_seg: "Maximum turn",
      asr_model: "Transcription model",
      model_hint: "First use downloads the model. Each entry shows the performance tag measured on this CPU: the recommended model is already the default.",
      download_model: "Download model",
      downloaded: "already downloaded",
      not_downloaded: "downloads on first use",
      downloading: "downloading…",
      download_started: "download started: the status bar shows progress",
      recommended: "recommended",
      gpu_hint: "The GPU may be busy with other processes (e.g. mining): before switching to CUDA, check that it is free. When in doubt, stay on int8 CPU.",
      device: "Device", compute: "Precision", language: "Language",
      threads: "CPU threads", beam: "Final beam", partial_interval: "Partial interval",
      hotwords: "Domain terms (hotwords)",
      hotwords_hint: "Product names, codes, acronyms: better transcription without fine-tuning.",
      filter_hall: "Filter hallucinated phrases over silence",
      preset: "Provider", model: "Model",
      key_hint: "Stored locally in data/secrets.json. Never sent back to the browser.",
      temperature: "Temperature", max_tokens: "Max tokens", trigger: "When to suggest",
      trig_q: "Only when the caller asks a question", trig_e: "After every finished turn",
      trig_m: "Only on demand (Ctrl+Space)", debounce: "Delay after the turn",
      ctx: "Context lines", ctx_compacted: "compacted context", sys_prompt: "System prompt", test_llm: "Test connection",
      ui_lang: "Interface language", accent: "Color", font_scale: "Text size",
      default_device: "System default", refresh_done: "Devices refreshed",
      show_partial: "Show partial text while I speak",
      demo_box: "Try without a microphone", demo_box_hint: "Plays a sample WAV through the whole pipeline (VAD → ASR → suggestion).",
      restore: "Restore", save: "Save",
      docs_folder: "Documentation folder",
      docs_hint: "Drop files (PDF, Markdown, TXT, HTML) in the folder: read locally and used as primary source.",
      docs_enabled: "Use documentation in suggestions",
      docs_k: "Passages used", reindex: "Reindex",
      web_mode: "Web search", web_fallback: "Only when documents are not enough",
      web_always: "Always, on every suggestion", web_off: "Never",
      web_hint: "Tavily first, Brave as automatic fallback.",
      web_max: "Web results",
      tavily_hint: "Stored in data/secrets.json, never sent back to the browser.",
      brave_hint: "Used only when Tavily fails or has no key.",
      test_web: "Test web search",
      tab_providers: "Providers",
      providers: "Providers", models: "Models", active_model: "Active model",
      manage: "Manage", add_provider: "Add provider", save_provider: "Save provider",
      add_model: "Add model", save_model: "Save model",
      protocol: "Protocol", name: "Name", label: "Label",
      extra_headers: "Extra headers (JSON)", needs_key: "Requires an API key",
      reasoning_toggle: "Supports the reasoning on/off parameter",
      free_model: "Free model", discover: "Discover", cancel: "Cancel",
      edit: "Edit", delete: "Delete", test: "Test", set_active: "Use",
      provider_saved: "Provider saved", model_saved: "Model saved",
      provider_deleted: "Provider deleted", model_deleted: "Model deleted",
      discover_none: "the provider returned no model",
      preview_badge: "preview", verified_badge: "verified",
      corrected_badge: "corrected", confirmed_badge: "confirmed",
      checking_sources: "checking sources…",
      check_empty: "pages unreadable: the draft stands",
      check_error: "verification failed",
      verified_meta: "verified on", pages: "pages",
      web_fast: "Instant answer from snippets, then page verification",
      deep_fetch: "Fetch cited pages to confirm or correct",
      deep_pages: "Pages to verify",
      docs_none: "no indexed document",
      reindex_done: "Documentation reindexed",
      web_ok: "web search ok",
      copy: "Copy", copied: "Copied", retry: "Retry",
      status_pronto: "ready", status_ascolto: "listening", status_pausa: "paused",
      status_errore: "audio error", status_demo: "demo", status_download: "downloading model…",
      status_ready: "engine ready",
      mic: "microphone", sys: "system", both: "microphone + system", none: "no source",
      demo_badge: "demo", auto_badge: "auto", manual_badge: "you",
      saved: "Settings saved", reset: "Settings restored",
      key_removed: "Key removed", no_devices: "No devices found",
    },
  };

  const S = {
    settings: {},
    devices: { inputs: [], loopbacks: [] },
    transcript: [],
    suggestions: [],
    docs: {},
    registry: { providers: [], models: [], active_model: "" },
    llm: {},
    running: false,
    stats: {},
    asr: {},
    lang: "it",
    ws: null,
    retry: 0,
  };

  const el = {};
  const wave = { data: new Array(80).fill(0), ctx: null, canvas: null, dpr: 1 };
  const openCards = new Map();

  document.addEventListener("DOMContentLoaded", init);

  async function init() {
    cacheDom();
    bindUi();
    setupWave();
    applyI18n(S.lang);
    setInterval(tickClock, 1000);
    tickClock();
    try {
      const snapshot = await fetchJson("/api/state");
      applySnapshot(snapshot);
    } catch (err) {
      toast("Server non raggiungibile: " + err.message, "err");
    }
    connect();
  }

  function cacheDom() {
    el.workspace = $("#workspace");
    el.transcript = $("#transcript");
    el.transcriptEmpty = $("#transcript-empty");
    el.partial = $("#partial");
    el.partialText = $("#partial-text");
    el.partialWho = $("#partial-who");
    el.partialTs = $("#partial-ts");
    el.suggestions = $("#suggestions");
    el.suggestionsEmpty = $("#suggestions-empty");
    el.drawer = $("#drawer");
    el.backdrop = $("#drawer-backdrop");
    el.toasts = $("#toasts");
    el.btnToggle = $("#btn-toggle");
    el.liveBadge = $("#live-badge");
    el.banner = $("#llm-banner");
    el.askInput = $("#ask-input");
    el.conn = $("#conn");
  }

  /* ------------------------------------------------------------------ utils */
  async function fetchJson(url, options) {
    const resp = await fetch(url, options);
    const text = await resp.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (_) { data = { raw: text }; }
    if (!resp.ok) {
      const msg = (data && (data.error || data.detail)) || resp.status + " " + resp.statusText;
      throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
    }
    return data;
  }

  function post(url, body) {
    return fetchJson(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body || {}),
    });
  }

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function t(key) {
    return (I18N[S.lang] && I18N[S.lang][key]) || I18N.it[key] || key;
  }

  function toast(message, kind) {
    const node = document.createElement("div");
    node.className = "toast " + (kind || "");
    node.textContent = message;
    el.toasts.appendChild(node);
    setTimeout(() => {
      node.style.opacity = "0";
      node.style.transform = "translateY(6px)";
      setTimeout(() => node.remove(), 260);
    }, 3800);
  }

  function timeOf(epochSeconds) {
    const d = new Date((epochSeconds || Date.now() / 1000) * 1000);
    return d.toLocaleTimeString(S.lang === "en" ? "en-GB" : "it-IT", { hour12: false });
  }

  function tickClock() {
    const now = new Date();
    $("#clock").textContent = now.toLocaleTimeString(S.lang === "en" ? "en-GB" : "it-IT", { hour12: false });
  }

  /* ------------------------------------------------------------------ i18n */
  function applyI18n(lang) {
    S.lang = I18N[lang] ? lang : "it";
    document.documentElement.lang = S.lang;
    $$("[data-i18n]").forEach((node) => {
      const key = node.dataset.i18n;
      if (I18N[S.lang][key]) node.textContent = I18N[S.lang][key];
    });
    $$("[data-i18n-ph]").forEach((node) => {
      const key = node.dataset.i18nPh;
      if (I18N[S.lang][key]) node.placeholder = I18N[S.lang][key];
    });
    $$("#lang-switch button").forEach((b) => b.classList.toggle("active", b.dataset.lang === S.lang));
    if (S.running) setToggle(true);
    localizeStatus($("#status-text").dataset.raw || "");
    renderSourceLabel();
  }

  function localizeStatus(raw) {
    const map = {
      "pronto": "status_pronto", "in ascolto": "status_ascolto", "in pausa": "status_pausa",
      "errore audio": "status_errore", "demo finita": "status_demo", "motore pronto": "status_ready",
      "in ascolto…": "status_ascolto",
    };
    if (!raw) return;
    const node = $("#status-text");
    node.dataset.raw = raw;
    if (map[raw]) node.textContent = t(map[raw]);
    else if (raw.startsWith("demo:")) node.textContent = t("status_demo") + raw.slice(4);
    else if (raw.startsWith("carico il modello") || raw.includes("scarico")) node.textContent = t("status_download");
    else node.textContent = raw;
  }

  /* ------------------------------------------------------------------ WS */
  function connect() {
    const proto = location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${location.host}/ws`);
    S.ws = ws;
    setConn("connecting");

    ws.onopen = () => { S.retry = 0; setConn("ok"); };
    ws.onclose = () => {
      setConn("bad");
      const delay = Math.min(6000, 800 * ++S.retry);
      setTimeout(connect, delay);
    };
    ws.onerror = () => setConn("bad");
    ws.onmessage = (evt) => {
      let data;
      try { data = JSON.parse(evt.data); } catch (_) { return; }
      handleEvent(data);
    };
    setInterval(() => {
      if (ws.readyState === WebSocket.OPEN) ws.send("ping");
    }, 20000);
  }

  function setConn(kind) {
    el.conn.classList.remove("ok", "bad");
    if (kind === "ok") el.conn.classList.add("ok");
    if (kind === "bad") el.conn.classList.add("bad");
    const label = document.getElementById("conn-label");
    if (label) label.textContent = kind === "ok" ? t("online") : kind === "bad" ? t("offline") : t("connecting");
  }

  function handleEvent(ev) {
    switch (ev.type) {
      case "snapshot": applySnapshot(ev); break;
      case "level": onLevel(ev); break;
      case "partial": onPartial(ev); break;
      case "final": break; // arriva anche come "line"
      case "line": onLine(ev.line); break;
      case "suggestion_start": onSuggestionStart(ev); break;
      case "suggestion_delta": onSuggestionDelta(ev); break;
      case "suggestion_done": onSuggestionDone(ev); break;
      case "status": onStatus(ev); break;
      case "stats": onStats(ev); break;
      case "state": onState(ev); break;
      case "settings": S.settings = ev.settings; applySettingsToForm(); break;
      case "asr_models":
        S.asr = S.asr || {};
        S.asr.models = ev.models || S.asr.models;
        renderModels();
        break;
      case "docs": S.docs = ev.docs || {}; renderDocsStats(); break;
      case "suggestion_context": onSuggestionContext(ev); break;
      case "suggestion_check": onSuggestionCheck(ev); break;
      case "suggestion_revision": onSuggestionRevision(ev); break;
      case "error": toast(ev.message || "Errore", "err"); break;
      case "cleared": clearTranscript(); clearSuggestions(); break;
      case "demo_done": toast("Demo completata", "ok"); break;
      case "pong": break;
      default: break;
    }
  }

  /* ------------------------------------------------------------------ snapshot */
  function applySnapshot(snap) {
    S.settings = snap.settings || {};
    S.devices = snap.devices || S.devices;
    S.running = !!snap.running;
    S.stats = snap.stats || {};
    S.asr = snap.asr || {};
    S.lang = S.settings.ui_language || "it";

    renderDevices();
    renderPresets();
    renderModels();
    applySettingsToForm();
    applyI18n(S.lang);
    setToggle(S.running);
    $("#status-text").dataset.raw = snap.status || "";
    localizeStatus(snap.status || "");
    $("#pill-asr-val").textContent = S.asr.status || "idle";
    $("#pill-asr").classList.toggle("on", S.asr.status === "ready");
    $("#pill-asr").classList.toggle("err", S.asr.status === "error");
    updateLlmPill();
    updateDeviceLabel();
    onStats(S.stats);

    S.docs = snap.docs || {};
    renderDocsStats();
    S.registry = snap.registry || S.registry;
    S.llm = snap.llm || S.llm;
    renderRegistry();

    S.transcript = snap.transcript || [];
    renderTranscript();
    S.suggestions = snap.suggestions || [];
    renderSuggestions();
    if (snap.capture_error) toast(snap.capture_error, "err");
  }

  function applySettingsToForm() {
    const s = S.settings || {};
    const set = (name, value) => {
      const node = $("#f-" + name);
      if (!node) return;
      if (node.type === "checkbox") node.checked = !!value;
      else node.value = value == null ? "" : value;
    };
    ["input_device", "system_device", "gain_db", "vad_backend", "vad_threshold", "end_silence_ms",
      "min_speech_ms", "max_segment_s", "model", "device", "compute_type", "language", "cpu_threads",
      "beam_final", "partial_interval_ms", "hotwords", "filter_hallucinations",
      "llm_temperature", "llm_max_tokens", "llm_trigger",
      "llm_debounce_ms", "llm_context_lines", "llm_system_prompt", "ui_language", "font_scale",
      "show_partial", "docs_folder", "docs_enabled", "docs_top_k", "web_search_mode",
      "web_search_max_results", "web_fast_answer", "deep_fetch_enabled", "deep_fetch_pages",
      "record_audio", "call_logs", "recordings_folder", "record_segment_minutes", "calls_folder"].forEach((key) => set(key, s[key]));

    const tavily = $("#f-tavily_api_key");
    const brave = $("#f-brave_api_key");
    if (tavily) {
      tavily.value = "";
      tavily.placeholder = s.has_tavily_key ? `•••••••• ${s.tavily_key_hint || ""}` : "tvly-…";
    }
    if (brave) {
      brave.value = "";
      brave.placeholder = s.has_brave_key ? `•••••••• ${s.brave_key_hint || ""}` : "BSA…";
    }
    renderDocsStats();

    $$("#f-source button").forEach((b) => b.classList.toggle("active", b.dataset.value === (s.source || "mic")));
    $$("#f-channel_mode button").forEach((b) => b.classList.toggle("active", b.dataset.value === (s.channel_mode || "split")));
    const channelField = $("#field-channel_mode");
    if (channelField) channelField.hidden = (s.source || "mic") !== "both";
    $$("#f-accent .sw").forEach((b) => b.classList.toggle("active", b.dataset.value === (s.accent || "emerald")));
    document.documentElement.dataset.accent = s.accent || "emerald";
    document.documentElement.style.setProperty("--fs", s.font_scale || 1);
    document.documentElement.style.setProperty("--split", (s.split_pct || 58) + "%");
    updateRangeLabels();
    updateLlmPill();
    updateDeviceLabel();
    $("#llm-banner").hidden = !!(s.llm_ready || s.has_api_key);
    const keyField = $("#f-docs_folder");
    if (keyField) keyField.placeholder = s.docs_folder_resolved || "docs";
  }

  function updateRangeLabels() {
    const pairs = [
      ["f-gain_db", "v-gain", (v) => `${v} dB`],
      ["f-vad_threshold", "v-vad", (v) => Number(v).toFixed(2)],
      ["f-end_silence_ms", "v-end", (v) => `${v} ms`],
      ["f-min_speech_ms", "v-min", (v) => `${v} ms`],
      ["f-max_segment_s", "v-max", (v) => `${v} s`],
      ["f-partial_interval_ms", "v-partial", (v) => `${v} ms`],
      ["f-llm_temperature", "v-temp", (v) => Number(v).toFixed(2)],
      ["f-llm_debounce_ms", "v-debounce", (v) => `${v} ms`],
      ["f-llm_context_lines", "v-ctx", (v) => `${v}`],
      ["f-font_scale", "v-font", (v) => `${Math.round(Number(v) * 100)}%`],
      ["f-docs_top_k", "v-docs-k", (v) => `${v}`],
      ["f-web_search_max_results", "v-web-max", (v) => `${v}`],
      ["f-deep_fetch_pages", "v-deep-pages", (v) => `${v}`],
      ["f-record_segment_minutes", "v-record_segment", (v) => `${v} min`],
    ];
    pairs.forEach(([inputId, labelId, fmt]) => {
      const input = $("#" + inputId);
      const label = $("#" + labelId);
      if (input && label) label.textContent = fmt(input.value || 0);
    });
  }

  /* ------------------------------------------------------------------ devices */
  function renderDevices() {
    const inputs = S.devices.inputs || [];
    const loops = S.devices.loopbacks || [];
    const inputSel = $("#f-input_device");
    const sysSel = $("#f-system_device");
    const currentIn = S.settings.input_device;
    const currentSys = S.settings.system_device;
    inputSel.innerHTML = `<option value="">${esc(t("default_device"))}</option>` +
      inputs.map((d) => `<option value="${d.index}">${esc(d.name)}${d.is_default ? " ★" : ""} · ${esc(d.hostapi)}</option>`).join("");
    sysSel.innerHTML = `<option value="">Altoparlante predefinito</option>` +
      loops.map((d) => `<option value="${esc(d.id)}">${esc(d.name)}</option>`).join("");
    inputSel.value = currentIn == null ? "" : String(currentIn);
    sysSel.value = currentSys || "";
    if (!loops.length) sysSel.options[0].textContent = "Loopback non disponibile";
    if (!inputs.length && !loops.length) toast(t("no_devices"), "err");
  }

  function renderPresets() {
    // il selettore dei provider è ora nella scheda dedicata
    const sel = $("#f-llm_preset");
    if (!sel) return;
    const presets = (S.settings.llm_presets || []);
    sel.innerHTML = presets.map((p) => `<option value="${p.id}">${esc(p.label)}</option>`).join("");
    sel.value = S.settings.llm_preset || "openai";
  }

  function asrModels() {
    const fromState = (S.asr && Array.isArray(S.asr.models)) ? S.asr.models : null;
    return fromState && fromState.length ? fromState : (S.settings.asr_models || []);
  }

  function modelById(id) {
    return asrModels().find((m) => m.id === id) || null;
  }

  function modelNote(model) {
    if (!model) return "";
    return S.lang === "en" ? (model.note_en || "") : (model.note_it || "");
  }

  function renderModels() {
    const list = asrModels();
    const sel = $("#f-model");
    if (!sel) return;
    const current = S.settings.model || S.settings.model_default || (list[0] && list[0].id) || "";
    sel.innerHTML = list.map((m) => {
      const badge = m.recommended ? ` · ★ ${t("recommended")}` : "";
      return `<option value="${esc(m.id)}">${esc(m.label)} · ${esc(String(m.size_mb))} MB · ${esc(m.rt_factor || "")}${badge}</option>`;
    }).join("");
    sel.value = current;
    const active = modelById(current) || list[0] || null;
    if (active) sel.value = active.id;
    $("#model-chip").textContent = active ? `${active.label} · ${active.rt_factor}` : (S.settings.model || "");
    renderModelTag();
  }

  function renderModelTag() {
    const sel = $("#f-model");
    if (!sel) return;
    const model = modelById(sel.value);
    const tag = $("#model-tag");
    if (tag) {
      tag.textContent = modelNote(model);
      tag.classList.toggle("recommended", !!(model && model.recommended));
    }
    const state = $("#model-download-state");
    const btn = $("#btn-model-download");
    const loading = !!(S.asr && S.asr.status === "loading");
    if (state) state.textContent = model ? (model.downloaded ? t("downloaded") : t("not_downloaded")) : "";
    if (btn) btn.disabled = !model || !!model.downloaded || loading;
  }

  async function downloadModel() {
    const sel = $("#f-model");
    const model = modelById(sel.value);
    if (!model) return;
    const btn = $("#btn-model-download");
    const state = $("#model-download-state");
    if (btn) btn.disabled = true;
    if (state) state.textContent = t("downloading");
    try {
      await post("/api/asr/download", { model: model.id });
      toast(t("download_started"), "ok");
    } catch (err) {
      toast(err.message, "err");
      if (btn) btn.disabled = false;
      if (state) state.textContent = t("not_downloaded");
    }
  }

  function updateDeviceLabel() {
    const s = S.settings || {};
    let label = s.source === "both" && s.channel_mode === "split"
      ? (S.lang === "en" ? "Operator + Caller" : "Operatore + Cliente")
      : t(s.source || "mic");
    if (s.source === "mic" || s.source === "both") {
      const dev = (S.devices.inputs || []).find((d) => d.index === s.input_device);
      if (dev) label += " · " + dev.name;
    }
    if (s.source === "system" || s.source === "both") {
      const dev = (S.devices.loopbacks || []).find((d) => d.id === s.system_device);
      if (dev) label += " · " + dev.name;
    }
    $("#device-label").textContent = label;
    renderSourceLabel();
  }

  function renderSourceLabel() {
    const map = { mic: "mic", system: "sys", both: "both" };
    $("#source-label").textContent = t(map[(S.settings || {}).source] || "mic");
  }

  function updateLlmPill() {
    const s = S.settings || {};
    const ready = !!(S.llm && S.llm.ready != null ? S.llm.ready : (s.llm_ready || s.has_api_key));
    const label = (S.llm && S.llm.model_label) || s.llm_model_label || s.llm_model || "llm";
    $("#pill-llm").classList.toggle("on", ready);
    $("#pill-llm").classList.toggle("demo", !ready);
    $("#pill-llm-val").textContent = ready ? label : "demo";
    $("#llm-chip").textContent = ready ? label : "demo";
  }

  /* ------------------------------------------------------------------ audio events */
  let silentTicks = 0;
  let silenceWarned = false;

  function onLevel(ev) {
    const db = Number(ev.db);
    $("#level-db").textContent = db < -55 ? "−∞ dB" : db.toFixed(0) + " dB";
    const norm = Math.max(0, Math.min(1, (db + 58) / 52));
    wave.data.push(norm);
    wave.data.shift();

    if (!S.running) { silentTicks = 0; silenceWarned = false; return; }
    if (db < -52) silentTicks += 1; else silentTicks = 0;
    if (silentTicks > 55 && !silenceWarned) {
      silenceWarned = true;
      toast(S.lang === "en"
        ? "No signal from the microphone: check mute and Windows privacy settings."
        : "Nessun segnale dal microfono: controlla il mute e i permessi microfono di Windows.", "err");
    }
  }

  function onPartial(ev) {
    if (S.settings.show_partial === false) return;
    el.transcriptEmpty.hidden = true;
    el.partial.hidden = false;
    const channel = ev.channel || "";
    const who = channel === "mic" ? "Operatore" : channel === "system" ? "Cliente" : "Chiamata";
    el.partial.className = "partial " + (channel === "mic" ? "operatore" : channel === "system" ? "cliente" : "");
    if (el.partialWho) el.partialWho.textContent = who;
    if (el.partialTs) el.partialTs.textContent = timeOf(Date.now() / 1000);
    el.partialText.textContent = ev.text || "";
    // il parziale deve restare sempre l'ultimo elemento, sotto le righe finali
    el.transcript.appendChild(el.partial);
    scrollIfNearBottom(el.transcript);
  }

  function onLine(line) {
    if (!line) return;
    S.transcript.push(line);
    if (S.transcript.length > 400) S.transcript.shift();
    el.transcriptEmpty.hidden = true;
    el.partial.hidden = true;
    el.partialText.textContent = "";
    el.transcript.appendChild(buildLine(line));
    el.transcript.appendChild(el.partial);
    scrollIfNearBottom(el.transcript);
    addTranscriptCount();
  }

  function buildLine(line) {
    const node = document.createElement("div");
    const speaker = (line.speaker || "").toLowerCase();
    node.className = "line " + (speaker.includes("client") ? "cliente" : speaker.includes("oper") ? "operatore" : "");
    node.innerHTML = `
      <span class="ts">${esc(timeOf(line.t))}</span>
      <div class="bubble">
        <span class="who">${esc(line.speaker || "Audio")}</span>
        <div>${esc(line.text)}</div>
        <span class="copy-line"><button class="icon-btn" title="${esc(t("copy"))}"><svg><use href="#i-copy"/></svg></button></span>
      </div>`;
    node.querySelector(".copy-line button").addEventListener("click", () => copyText(line.text));
    return node;
  }

  function renderTranscript() {
    $$(".line", el.transcript).forEach((n) => n.remove());
    el.transcriptEmpty.hidden = S.transcript.length > 0;
    S.transcript.forEach((line) => el.transcript.appendChild(buildLine(line)));
    el.transcript.appendChild(el.partial);
    el.transcript.scrollTop = el.transcript.scrollHeight;
    addTranscriptCount();
  }

  function clearTranscript() {
    S.transcript = [];
    $$(".line", el.transcript).forEach((n) => n.remove());
    el.partial.hidden = true;
    el.transcriptEmpty.hidden = false;
    addTranscriptCount();
  }

  function addTranscriptCount() {
    $("#stat-segments").textContent = S.stats.segments != null ? S.stats.segments : S.transcript.length;
    $("#stat-words").textContent = S.stats.words != null ? S.stats.words : "";
  }

  /* ------------------------------------------------------------------ suggestions */
  function cardById(id) {
    return el.suggestions.querySelector(`.card[data-id="${String(id).replace(/"/g, '')}"]`);
  }

  function onSuggestionStart(ev) {
    el.suggestionsEmpty.hidden = true;
    const card = document.createElement("article");
    card.className = "card";
    card.dataset.id = ev.id;
    if (ev.phase) card.dataset.phase = ev.phase;
    if (ev.revises) card.dataset.revises = ev.revises;
    const badge = ev.reason === "manual" ? t("manual_badge") : ev.reason === "question" ? t("auto_badge") : t("auto_badge");
    const phaseBadge = ev.phase === "draft"
      ? `<span class="badge preview">${esc(t("preview_badge"))}</span>`
      : ev.phase === "verified"
        ? `<span class="badge verified">${esc(t("verified_badge"))}</span>`
        : "";
    card.innerHTML = `
      <div class="card-head">
        <span>${esc(timeOf(Date.now() / 1000))}</span>
        <span class="badge">${esc(badge)}</span>${phaseBadge}
        <span class="grow"></span>
      </div>
      <div class="ctx"></div>
      <div class="sources"></div>
      <div class="verify"></div>
      <div class="body"><span class="text"></span><span class="caret"></span></div>
      <div class="card-foot"></div>`;
    el.suggestions.appendChild(card);
    openCards.set(ev.id, card);
    scrollIfNearBottom(el.suggestions);
  }

  function onSuggestionCheck(ev) {
    const card = cardById(ev.id);
    if (!card) return;
    const line = card.querySelector(".verify");
    if (!line) return;
    if (ev.status === "running") {
      line.className = "verify pending";
      line.innerHTML = `<span class="spinner"></span>${esc(t("checking_sources"))} · ${ev.urls || 0} URL`;
    } else if (ev.status === "ready") {
      line.className = "verify pending";
      line.innerHTML = `<span class="spinner"></span>${esc(t("verified_meta"))} ${ev.pages || 0} ${esc(t("pages"))} · ${ev.ms || 0} ms`;
    } else if (ev.status === "empty") {
      line.className = "verify";
      line.textContent = t("check_empty");
    } else if (ev.status === "error") {
      line.className = "verify err";
      line.textContent = t("check_error") + (ev.error ? ` · ${ev.error}` : "");
    }
  }

  function onSuggestionRevision(ev) {
    const card = cardById(ev.draft);
    if (!card) return;
    // la bozza resta "anteprima": il verdetto CONFERMATA/CORRETTA sta sulla
    // seconda card, così non sembra che la prima sia stata riscritta
    const line = card.querySelector(".verify");
    if (line && ev.pages) {
      line.className = "verify ok";
      line.textContent = `${t("verified_meta")} ${ev.pages} ${t("pages")} · ${ev.ms || 0} ms`;
    }
    card.dataset.revised = "1";
  }

  function onSuggestionContext(ev) {
    const card = openCards.get(ev.id);
    if (!card) return;
    const bits = [];
    const docs = (ev.docs || []).length;
    if (docs) bits.push(`${docs} doc`);
    if (ev.provider) bits.push(`web · ${ev.provider}${ev.ms ? ` · ${ev.ms} ms` : ""}`);
    card.querySelector(".ctx").textContent = bits.join(" · ");
    renderSources(card.querySelector(".sources"), [...(ev.docs || []), ...(ev.web || [])]);
  }

  function renderSources(container, sources) {
    if (!container) return;
    container.innerHTML = "";
    (sources || []).slice(0, 5).forEach((src) => {
      const isWeb = src.kind === "web";
      const node = document.createElement(isWeb ? "a" : "span");
      node.className = "chip " + (isWeb ? "web" : "doc");
      node.textContent = (isWeb ? "web · " : "doc · ") + (src.title || "fonte");
      node.title = isWeb ? (src.url || "") : (src.path || "");
      if (isWeb && src.url) {
        node.href = src.url;
        node.target = "_blank";
        node.rel = "noreferrer";
      }
      container.appendChild(node);
    });
  }

  function onSuggestionDelta(ev) {
    const card = openCards.get(ev.id);
    if (!card) return;
    const textNode = card.querySelector(".text");
    textNode.dataset.raw = (textNode.dataset.raw || "") + (ev.text || "");
    textNode.innerHTML = formatSuggestion(textNode.dataset.raw);
    scrollIfNearBottom(el.suggestions);
  }

  function onSuggestionDone(ev) {
    const s = ev.suggestion || {};
    let card = openCards.get(s.id);
    if (!card) {
      onSuggestionStart({ id: s.id, reason: s.reason });
      card = openCards.get(s.id);
    }
    const caret = card.querySelector(".caret");
    if (caret) caret.remove();
    const textNode = card.querySelector(".text");
    textNode.dataset.raw = s.text || (s.error ? s.error : "");
    textNode.innerHTML = formatSuggestion(textNode.dataset.raw);

    const head = card.querySelector(".card-head");
    if (s.demo) head.insertAdjacentHTML("beforeend", `<span class="badge demo">${esc(t("demo_badge"))}</span>`);
    if (s.error) {
      card.classList.add("error");
      head.insertAdjacentHTML("beforeend", `<span class="badge err">error</span>`);
    }
    if (s.phase === "draft") {
      card.classList.add("pending");
      const line = card.querySelector(".verify");
      if (line) {
        line.className = "verify pending";
        line.innerHTML = `<span class="spinner"></span>${esc(t("checking_sources"))}`;
      }
    }
    if (s.phase === "verified") {
      const changed = !!s.changed;
      card.classList.add(changed ? "corrected" : "verified");
      const phaseBadge = head.querySelector(".badge.verified");
      if (phaseBadge) {
        phaseBadge.className = "badge " + (changed ? "corrected" : "verified");
        phaseBadge.textContent = changed ? t("corrected_badge") : t("confirmed_badge");
      }
      const line = card.querySelector(".verify");
      if (line) {
        const v = s.verification || {};
        line.className = "verify ok";
        line.textContent = `${t("verified_meta")} ${v.pages || 0} ${t("pages")} · ${v.ms || 0} ms`;
      }
    }
    if (s.first_token_ms != null && !s.demo) {
      head.insertAdjacentHTML("beforeend", `<span class="grow"></span><span>${s.first_token_ms} ms</span>`);
    }
    if (s.sources && s.sources.length) {
      renderSources(card.querySelector(".sources"), s.sources);
    }
    if (s.retrieval) {
      const bits = [];
      if (s.retrieval.docs) bits.push(`${s.retrieval.docs} doc`);
      if (s.retrieval.web) bits.push(`web · ${s.retrieval.web}`);
      card.querySelector(".ctx").textContent = bits.join(" · ");
    }
    if (s.context && s.context.compacted) {
      const meta = card.querySelector(".ctx");
      if (meta) meta.textContent = [meta.textContent, t("ctx_compacted")].filter(Boolean).join(" · ");
    }

    const foot = card.querySelector(".card-foot");
    foot.innerHTML = "";
    if (s.text) {
      const copyBtn = document.createElement("button");
      copyBtn.className = "btn tiny";
      copyBtn.textContent = t("copy");
      copyBtn.addEventListener("click", () => copyText(s.text));
      foot.appendChild(copyBtn);
    }
    const retryBtn = document.createElement("button");
    retryBtn.className = "btn tiny";
    retryBtn.textContent = t("retry");
    retryBtn.addEventListener("click", () => ask(null));
    foot.appendChild(retryBtn);

    if (!S.suggestions.find((x) => x.id === s.id)) S.suggestions.push(s);
    openCards.delete(s.id);
    scrollIfNearBottom(el.suggestions);
  }

  function renderDocsStats() {
    const node = $("#docs-stats");
    if (!node) return;
    const d = S.docs || {};
    if (!d.files && !d.chunks) {
      node.innerHTML = `<span>${esc(t("docs_none"))}</span>` +
        (d.errors && d.errors.length ? `<div class="err">${esc(d.errors[0])}</div>` : "") +
        `<div>${esc(d.folder || (S.settings && S.settings.docs_folder_resolved) || "")}</div>`;
      return;
    }
    const names = (d.files_detail || []).slice(0, 3).map((f) => f.name).join(", ");
    node.innerHTML = `<div><b>${d.files}</b> file · <b>${d.chunks}</b> passaggi · ${d.chars} caratteri</div>` +
      (names ? `<div>${esc(names)}${(d.files_detail || []).length > 3 ? "…" : ""}</div>` : "") +
      `<div>${esc(d.folder || "")}</div>` +
      (d.errors && d.errors.length ? `<div class="err">${esc(d.errors[0])}</div>` : "");
  }

  function renderSuggestions() {
    $$(".card", el.suggestions).forEach((n) => n.remove());
    el.suggestionsEmpty.hidden = S.suggestions.length > 0;
    S.suggestions.forEach((s) => {
      onSuggestionStart({ id: s.id, reason: s.reason, phase: s.phase, revises: s.revises });
      onSuggestionDone({ suggestion: s });
    });
    S.suggestions.forEach((s) => {
      if (s.phase === "verified" && s.revises) {
        onSuggestionRevision({
          draft: s.revises,
          changed: !!s.changed,
          pages: (s.verification || {}).pages,
          ms: (s.verification || {}).ms,
        });
      }
    });
    el.suggestions.scrollTop = el.suggestions.scrollHeight;
  }

  function clearSuggestions() {
    S.suggestions = [];
    $$(".card", el.suggestions).forEach((n) => n.remove());
    el.suggestionsEmpty.hidden = false;
  }

  function formatSuggestion(text) {
    const labels = ["COSA DIRE", "COSA FARE", "DA CHIEDERE", "WHAT TO SAY", "WHAT TO DO", "ASK"];
    return String(text || "").split("\n").map((line) => {
      const match = line.match(new RegExp("^(" + labels.join("|") + "):"));
      if (match) {
        return `<span class="label">${esc(match[1])}:</span>${esc(line.slice(match[0].length))}`;
      }
      return esc(line);
    }).join("\n");
  }

  function scrollIfNearBottom(node) {
    const gap = node.scrollHeight - node.scrollTop - node.clientHeight;
    if (gap < 140) node.scrollTop = node.scrollHeight;
  }

  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text || "");
      toast(t("copied"), "ok");
    } catch (_) {
      toast("Clipboard non disponibile", "err");
    }
  }

  /* ------------------------------------------------------------------ status */
  function onStatus(ev) {
    localizeStatus(ev.message || "");
    if (ev.asr) {
      $("#pill-asr-val").textContent = ev.asr;
      $("#pill-asr").classList.toggle("on", ev.asr === "ready");
      $("#pill-asr").classList.toggle("err", ev.asr === "error");
      S.asr.status = ev.asr;
    }
    if (ev.capture) {
      $("#pill-audio").classList.toggle("on", ev.capture === "on" || ev.capture === "demo");
      $("#pill-audio").classList.toggle("err", ev.capture === "error");
      $("#pill-audio-val").textContent = ev.capture;
    }
  }

  function onStats(stats) {
    S.stats = stats || {};
    $("#stat-segments").textContent = stats.segments || 0;
    $("#stat-words").textContent = stats.words || 0;
    $("#stat-latency").textContent = stats.avg_final_ms ? Math.round(stats.avg_final_ms) + " ms" : "—";
    $("#stat-rtf").textContent = stats.avg_rtf ? Number(stats.avg_rtf).toFixed(2) : "—";
  }

  function onState(ev) {
    S.running = !!ev.running;
    if (!S.running) { silentTicks = 0; silenceWarned = false; }
    setToggle(S.running);
    $("#pill-audio").classList.toggle("on", S.running);
    if (!S.running) $("#pill-audio").classList.remove("on");
  }

  function setToggle(running) {
    el.btnToggle.innerHTML = `<svg><use href="#i-${running ? "stop" : "play"}"/></svg><span>${running ? t("stop") : t("start")}</span>`;
    el.btnToggle.classList.toggle("primary", !running);
    el.btnToggle.classList.toggle("danger", running);
    el.liveBadge.classList.toggle("on", running);
    $("#live-badge span").textContent = running ? t("live") : "off";
    $("#pill-audio-val").textContent = running ? "on" : "off";
  }

  /* ------------------------------------------------------------------ waveform */
  function setupWave() {
    wave.canvas = $("#wave");
    wave.ctx = wave.canvas.getContext("2d");
    resizeWave();
    window.addEventListener("resize", resizeWave);
    requestAnimationFrame(drawWave);
  }

  function resizeWave() {
    const dpr = window.devicePixelRatio || 1;
    wave.dpr = dpr;
    const rect = wave.canvas.getBoundingClientRect();
    wave.canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    wave.canvas.height = Math.max(1, Math.floor(86 * dpr));
  }

  function drawWave() {
    const ctx = wave.ctx;
    const w = wave.canvas.width;
    const h = wave.canvas.height;
    const dpr = wave.dpr;
    ctx.clearRect(0, 0, w, h);

    const accent = getComputedStyle(document.documentElement).getPropertyValue("--accent").trim() || "#10b981";
    const count = wave.data.length;
    const gap = 2.2 * dpr;
    const barW = Math.max(1.4 * dpr, (w - gap * count) / count);
    const mid = h / 2;

    ctx.save();
    ctx.beginPath();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, accent);
    grad.addColorStop(1, "rgba(16,185,129,0.25)");
    ctx.fillStyle = grad;
    ctx.shadowColor = accent;
    ctx.shadowBlur = 8 * dpr;

    wave.data.forEach((value, index) => {
      const amplitude = Math.max(0.035, value) * (h * 0.42);
      const x = index * (barW + gap);
      const radius = Math.min(barW / 2, 3 * dpr);
      roundRect(ctx, x, mid - amplitude, barW, amplitude * 2, radius);
      ctx.fill();
    });
    ctx.restore();

    requestAnimationFrame(drawWave);
  }

  function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.arcTo(x + w, y, x + w, y + h, r);
    ctx.arcTo(x + w, y + h, x, y + h, r);
    ctx.arcTo(x, y + h, x, y, r);
    ctx.arcTo(x, y, x + w, y, r);
    ctx.closePath();
  }

  /* ------------------------------------------------------------------ actions */
  async function toggleCapture() {
    el.btnToggle.disabled = true;
    try {
      if (S.running) {
        await post("/api/stop");
        S.running = false;
      } else {
        await post("/api/start");
        S.running = true;
      }
      setToggle(S.running);
    } catch (err) {
      toast(err.message, "err");
    } finally {
      el.btnToggle.disabled = false;
    }
  }

  async function ask(question) {
    const q = question !== undefined ? question : (el.askInput.value.trim() || null);
    if (question === null) el.askInput.value = "";
    try {
      await post("/api/ask", { question: q });
    } catch (err) {
      toast(err.message, "err");
    }
  }

  function collectSettings() {
    const out = {};
    const numeric = new Set(["gain_db", "vad_threshold", "end_silence_ms", "min_speech_ms", "max_segment_s",
      "cpu_threads", "beam_final", "partial_interval_ms", "llm_temperature", "llm_max_tokens",
      "llm_debounce_ms", "llm_context_lines", "font_scale", "split_pct", "docs_top_k",
      "web_search_max_results", "deep_fetch_pages", "record_segment_minutes"]);
    $$(".tab-page [id^='f-']").forEach((node) => {
      const name = node.id.slice(2);
      if (["llm_api_key", "tavily_api_key", "brave_api_key", "accent", "source"].includes(name)) return;
      if (node.type === "checkbox") out[name] = node.checked;
      else if (numeric.has(name)) out[name] = Number(node.value);
      else out[name] = node.value;
    });
    out.source = ($$("#f-source button.active")[0] || { dataset: { value: "mic" } }).dataset.value;
    out.channel_mode = ($$("#f-channel_mode button.active")[0] || { dataset: { value: "split" } }).dataset.value;
    out.accent = ($$("#f-accent .sw.active")[0] || { dataset: { value: "emerald" } }).dataset.value;
    if (out.input_device === "") out.input_device = null;
    else if (out.input_device != null) out.input_device = Number(out.input_device);
    if (!out.system_device) out.system_device = null;
    const keyNode = $("#f-llm_api_key");
    const key = keyNode ? keyNode.value.trim() : "";
    if (key) out.llm_api_key = key;
    const tavily = $("#f-tavily_api_key").value.trim();
    if (tavily) out.tavily_api_key = tavily;
    const brave = $("#f-brave_api_key").value.trim();
    if (brave) out.brave_api_key = brave;
    return out;
  }

  async function saveSettings() {
    const payload = collectSettings();
    try {
      const resp = await post("/api/settings", payload);
      S.settings = resp.settings || S.settings;
      applySettingsToForm();
      renderModels();
      const keyNode = $("#f-llm_api_key");
      if (keyNode) keyNode.value = "";
      toast(t("saved"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function resetSettings() {
    try {
      const resp = await post("/api/settings/reset");
      S.settings = resp.settings || S.settings;
      applySettingsToForm();
      renderDevices();
      renderModels();
      renderPresets();
      toast(t("reset"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function removeKey() {
    try {
      const resp = await post("/api/settings", { clear_api_key: true });
      S.settings = resp.settings || S.settings;
      applySettingsToForm();
      toast(t("key_removed"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function refreshDevices() {
    try {
      S.devices = await fetchJson("/api/devices");
      renderDevices();
      toast(t("refresh_done"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function reindexDocs() {
    const btn = $("#btn-reindex");
    btn.disabled = true;
    const label = btn.querySelector("span");
    if (label) label.textContent = "…";
    try {
      const resp = await post("/api/docs/reindex");
      S.docs = resp.docs || {};
      renderDocsStats();
      toast(t("reindex_done"), "ok");
    } catch (err) {
      toast(err.message, "err");
    } finally {
      btn.disabled = false;
      if (label) label.textContent = t("reindex");
    }
  }

  async function testWeb() {
    const node = $("#web-test-result");
    node.className = "test-result";
    node.textContent = "…";
    try {
      const resp = await post("/api/web/test", {});
      if (resp.ok) {
        node.className = "test-result ok";
        node.textContent = `${resp.provider} · ${resp.ms} ms · ${resp.results.length} risultati`;
      } else {
        node.className = "test-result err";
        node.textContent = (resp.errors || []).join(" | ") || "nessun risultato";
      }
    } catch (err) {
      node.className = "test-result err";
      node.textContent = err.message;
    }
  }

  async function testLlm() {
    const node = $("#llm-test-result");
    node.className = "test-result";
    node.textContent = "…";
    try {
      const resp = await post("/api/llm/test");
      node.className = "test-result " + (resp.ok ? "ok" : "err");
      node.textContent = resp.ok ? `${resp.latency_ms} ms · ${resp.reply || "ok"}` : resp.error;
    } catch (err) {
      node.className = "test-result err";
      node.textContent = err.message;
    }
  }

  /* ------------------------------------------------------------------ registry */
  function registryData() {
    return S.registry || { providers: [], models: [] };
  }

  function applyRegistry(resp) {
    if (!resp) return;
    if (resp.registry) S.registry = resp.registry;
    if (resp.llm) S.llm = resp.llm;
    if (S.settings) {
      S.settings.llm_ready = !!(S.llm && S.llm.ready);
      S.settings.llm_model = (S.llm && S.llm.model) || S.settings.llm_model;
      S.settings.llm_model_label = (S.llm && S.llm.model_label) || S.settings.llm_model_label;
      S.settings.llm_provider_label = (S.llm && S.llm.provider_label) || S.settings.llm_provider_label;
      S.settings.llm_base_url = (S.llm && S.llm.base_url) || S.settings.llm_base_url;
    }
    renderRegistry();
  }

  function regBtn(label, fn, cls) {
    const button = document.createElement("button");
    button.className = "btn tiny " + (cls || "");
    button.textContent = label;
    button.addEventListener("click", fn);
    return button;
  }

  function renderRegistry() {
    const reg = registryData();
    const models = reg.models || [];
    const providers = reg.providers || [];
    const activeKey = reg.active_model || "";
    const active = models.find((m) => m.key === activeKey) || reg.active || null;
    const provider = active ? providers.find((p) => p.id === active.provider) : null;

    const name = $("#active-model-name");
    if (name) name.textContent = active ? active.label : "—";
    const sub = $("#active-model-provider");
    if (sub) sub.textContent = provider
      ? `${provider.label} · ${provider.protocol_label || provider.protocol} · ${provider.base_url}`
      : "";

    const select = $("#f-active_model");
    if (select) {
      select.innerHTML = providers.map((p) => {
        const rows = models.filter((m) => m.provider === p.id);
        if (!rows.length) return "";
        return `<optgroup label="${esc(p.label)}">` +
          rows.map((m) => `<option value="${esc(m.key)}">${esc(m.label)}${m.free && !/free/i.test(m.label) ? " · free" : ""}</option>`).join("") +
          "</optgroup>";
      }).join("");
      select.value = activeKey;
    }

    const hint = $("#active-model-hint");
    if (hint) {
      hint.textContent = provider
        ? `${provider.has_key ? (S.lang === "en" ? "key set" : "chiave impostata") : (provider.needs_key ? (S.lang === "en" ? "key missing" : "chiave mancante") : (S.lang === "en" ? "no key needed" : "nessuna chiave necessaria"))}`
        : "";
    }

    renderProviderList(providers, active ? active.provider : "");
    renderModelList(providers, models, activeKey);
    updateLlmPill();
  }

  function renderProviderList(providers, activeProviderId) {
    const box = $("#provider-list");
    if (!box) return;
    box.innerHTML = "";
    providers.forEach((p) => {
      const row = document.createElement("div");
      row.className = "registry-row" + (p.id === activeProviderId ? " active" : "");
      const keyTag = p.has_key
        ? `<span class="tag ok">key</span>`
        : `<span class="tag ${p.needs_key ? "warn" : ""}">${p.needs_key ? "no key" : "key opt."}</span>`;
      row.innerHTML = `<div class="top"><b>${esc(p.label)}</b>` +
        `<span class="tag info">${esc(p.protocol_label || p.protocol)}</span>${keyTag}` +
        `<span class="tag">${p.models_count || 0} ${esc(t("models"))}</span></div>` +
        `<div class="meta">${esc(p.base_url)}</div>` +
        (p.key_hint ? `<div class="meta">${esc(p.key_hint)}</div>` : "");
      const actions = document.createElement("div");
      actions.className = "actions";
      actions.append(
        regBtn(t("test"), () => testProvider(p.id, row)),
        regBtn(t("edit"), () => editProvider(p)),
        regBtn(t("delete"), () => deleteProvider(p.id))
      );
      row.appendChild(actions);
      box.appendChild(row);
    });
    const count = $("#registry-count");
    if (count) count.textContent = `${providers.length}`;
  }

  function renderModelList(providers, models, activeKey) {
    const box = $("#model-list");
    if (!box) return;
    box.innerHTML = "";
    models.forEach((m) => {
      const provider = providers.find((p) => p.id === m.provider);
      const row = document.createElement("div");
      row.className = "registry-row" + (m.key === activeKey ? " active" : "");
      const tags = [
        m.free ? `<span class="tag ok">free</span>` : "",
        m.reasoning && m.reasoning !== "auto" ? `<span class="tag">reasoning ${esc(m.reasoning)}</span>` : "",
        m.key === activeKey ? `<span class="tag info">${esc(t("active_model"))}</span>` : "",
      ].join("");
      row.innerHTML = `<div class="top"><b>${esc(m.label)}</b>${tags}</div>` +
        `<div class="meta">${esc(provider ? provider.label : m.provider)} · ${esc(m.id)}</div>`;
      const actions = document.createElement("div");
      actions.className = "actions";
      if (m.key !== activeKey) actions.append(regBtn(t("set_active"), () => setActiveModel(m.key)));
      actions.append(regBtn(t("edit"), () => editModel(m)), regBtn(t("delete"), () => deleteModel(m.key)));
      row.appendChild(actions);
      box.appendChild(row);
    });
    const count = $("#model-count");
    if (count) count.textContent = `${models.length}`;
  }

  function resetProviderForm() {
    ["rp-id", "rp-label", "rp-base_url", "rp-api_key", "rp-extra_headers"].forEach((id) => {
      const node = $("#" + id);
      if (node) node.value = "";
    });
    $("#rp-protocol").value = "openai";
    $("#rp-needs_key").checked = true;
    $("#rp-supports_reasoning_toggle").checked = false;
    $("#provider-form-title").textContent = t("add_provider");
    $("#provider-form-wrap").open = false;
  }

  function editProvider(p) {
    $("#rp-id").value = p.id;
    $("#rp-label").value = p.label || "";
    $("#rp-protocol").value = p.protocol || "openai";
    $("#rp-base_url").value = p.base_url || "";
    $("#rp-api_key").value = "";
    $("#rp-api_key").placeholder = p.has_key ? `${p.key_hint || ""} — lascia vuoto per non cambiarla` : "API key";
    $("#rp-extra_headers").value = p.extra_headers && Object.keys(p.extra_headers).length ? JSON.stringify(p.extra_headers) : "";
    $("#rp-needs_key").checked = !!p.needs_key;
    $("#rp-supports_reasoning_toggle").checked = !!p.supports_reasoning_toggle;
    $("#provider-form-title").textContent = `${t("edit")}: ${p.label}`;
    $("#provider-form-wrap").open = true;
    $("#provider-form-wrap").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function saveProvider() {
    let headers = {};
    const rawHeaders = $("#rp-extra_headers").value.trim();
    if (rawHeaders) {
      try { headers = JSON.parse(rawHeaders); } catch (_) { toast("JSON header non valido", "err"); return; }
    }
    const payload = {
      label: $("#rp-label").value.trim(),
      protocol: $("#rp-protocol").value,
      base_url: $("#rp-base_url").value.trim(),
      needs_key: $("#rp-needs_key").checked,
      supports_reasoning_toggle: $("#rp-supports_reasoning_toggle").checked,
      extra_headers: headers,
      api_key: $("#rp-api_key").value.trim(),
    };
    const id = $("#rp-id").value.trim();
    if (id) payload.id = id;
    try {
      const resp = await post("/api/registry/providers", payload);
      applyRegistry(resp);
      resetProviderForm();
      toast(t("provider_saved"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function deleteProvider(id) {
    if (!confirm(`Eliminare ${id} e i suoi modelli?`)) return;
    try {
      const resp = await fetchJson(`/api/registry/providers/${encodeURIComponent(id)}`, { method: "DELETE" });
      applyRegistry(resp);
      toast(t("provider_deleted"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function testProvider(id, row) {
    const out = document.createElement("span");
    out.className = "test-result";
    out.textContent = "…";
    row.appendChild(out);
    try {
      const resp = await post("/api/registry/test", { provider_id: id });
      out.className = "test-result " + (resp.ok ? "ok" : "err");
      out.textContent = resp.ok
        ? `${resp.provider || id} · ${resp.latency_ms} ms · ${resp.reply || "ok"}`
        : (resp.error || "errore");
    } catch (err) {
      out.className = "test-result err";
      out.textContent = err.message;
    }
  }

  function resetModelForm() {
    ["rm-key", "rm-id", "rm-label"].forEach((id) => { const n = $("#" + id); if (n) n.value = ""; });
    $("#rm-reasoning").value = "auto";
    $("#rm-max_tokens").value = 0;
    $("#rm-free").checked = false;
    $("#model-form-title").textContent = t("add_model");
    $("#model-form-wrap").open = false;
    const hint = $("#discover-hint");
    if (hint) hint.textContent = "";
  }

  function editModel(m) {
    $("#rm-key").value = m.key;
    $("#rm-provider").value = m.provider;
    $("#rm-id").value = m.id;
    $("#rm-label").value = m.label || "";
    $("#rm-reasoning").value = m.reasoning || "auto";
    $("#rm-max_tokens").value = m.max_tokens || 0;
    $("#rm-free").checked = !!m.free;
    $("#model-form-title").textContent = `${t("edit")}: ${m.label}`;
    $("#model-form-wrap").open = true;
    $("#model-form-wrap").scrollIntoView({ behavior: "smooth", block: "nearest" });
  }

  async function saveModel() {
    const payload = {
      id: $("#rm-id").value.trim(),
      label: $("#rm-label").value.trim(),
      provider: $("#rm-provider").value,
      reasoning: $("#rm-reasoning").value,
      max_tokens: Number($("#rm-max_tokens").value || 0),
      free: $("#rm-free").checked,
    };
    if (!payload.id) { toast("ID modello mancante", "err"); return; }
    try {
      const resp = await post("/api/registry/models", payload);
      applyRegistry(resp);
      resetModelForm();
      toast(t("model_saved"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function deleteModel(key) {
    if (!confirm(`Eliminare il modello ${key}?`)) return;
    try {
      const resp = await post("/api/registry/models/delete", { key });
      applyRegistry(resp);
      toast(t("model_deleted"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function setActiveModel(key) {
    try {
      const resp = await post("/api/registry/active", { model_key: key });
      applyRegistry(resp);
      toast(t("saved"), "ok");
    } catch (err) {
      toast(err.message, "err");
    }
  }

  async function discoverModels() {
    const provider = $("#rm-provider").value;
    const hint = $("#discover-hint");
    hint.className = "test-result";
    hint.textContent = "…";
    try {
      const resp = await post("/api/registry/discover", { provider_id: provider });
      if (!resp.ok) {
        hint.className = "test-result err";
        hint.textContent = resp.error || t("discover_none");
        return;
      }
      const list = $("#model-id-options");
      list.innerHTML = (resp.models || []).map((id) => `<option value="${esc(id)}"></option>`).join("");
      hint.className = "test-result ok";
      hint.textContent = `${resp.count} ${t("models")}`;
      if (!$("#rm-id").value && resp.models && resp.models.length) $("#rm-id").value = resp.models[0];
    } catch (err) {
      hint.className = "test-result err";
      hint.textContent = err.message;
    }
  }

  function bindRegistryUi() {
    const go = $("#btn-goto-providers");
    if (go) go.addEventListener("click", () => {
      const tab = $(`#tabs .tab[data-tab="providers"]`);
      if (tab) tab.click();
    });
    const saveP = $("#btn-save-provider");
    if (saveP) saveP.addEventListener("click", saveProvider);
    const cancelP = $("#btn-cancel-provider");
    if (cancelP) cancelP.addEventListener("click", resetProviderForm);
    const saveM = $("#btn-save-model");
    if (saveM) saveM.addEventListener("click", saveModel);
    const cancelM = $("#btn-cancel-model");
    if (cancelM) cancelM.addEventListener("click", resetModelForm);
    const discover = $("#btn-discover-models");
    if (discover) discover.addEventListener("click", discoverModels);
    const active = $("#f-active_model");
    if (active) active.addEventListener("change", () => setActiveModel(active.value));
  }

  /* ------------------------------------------------------------------ bindings */
  function bindUi() {
    el.btnToggle.addEventListener("click", toggleCapture);
    $("#btn-settings").addEventListener("click", () => openDrawer(true));
    $("#drawer-close").addEventListener("click", () => openDrawer(false));
    el.backdrop.addEventListener("click", () => openDrawer(false));
    $("#banner-open").addEventListener("click", () => openDrawer(true, "llm"));
    $("#btn-save").addEventListener("click", saveSettings);
    $("#btn-reset-settings").addEventListener("click", resetSettings);
    $("#btn-refresh-devices").addEventListener("click", refreshDevices);
    $("#btn-test-llm").addEventListener("click", testLlm);
    $("#btn-reindex").addEventListener("click", reindexDocs);
    $("#btn-test-web").addEventListener("click", testWeb);
    $("#f-model").addEventListener("change", renderModelTag);
    $("#btn-model-download").addEventListener("click", downloadModel);
    $("#btn-clear").addEventListener("click", async () => {
      try { await post("/api/reset"); clearTranscript(); clearSuggestions(); } catch (err) { toast(err.message, "err"); }
    });
    $("#btn-ask").addEventListener("click", () => ask());
    el.askInput.addEventListener("keydown", (evt) => {
      if (evt.key === "Enter" && !evt.shiftKey) {
        evt.preventDefault();
        ask();
      }
    });

    $$("#lang-switch button").forEach((btn) => btn.addEventListener("click", async () => {
      S.lang = btn.dataset.lang;
      applyI18n(S.lang);
      renderTranscript();
      renderSuggestions();
      $("#f-ui_language").value = S.lang;
      $("#f-language").value = S.lang;
      try { await post("/api/settings", { ui_language: S.lang, language: S.lang }); } catch (_) {}
    }));

    $$("#tabs .tab").forEach((tab) => tab.addEventListener("click", () => {
      $$("#tabs .tab").forEach((x) => x.classList.toggle("active", x === tab));
      $$(".tab-page").forEach((page) => page.classList.toggle("active", page.dataset.page === tab.dataset.tab));
    }));

    $$("#f-source button").forEach((btn) => btn.addEventListener("click", () => {
      $$("#f-source button").forEach((b) => b.classList.toggle("active", b === btn));
      S.settings.source = btn.dataset.value;
      const channelField = $("#field-channel_mode");
      if (channelField) channelField.hidden = btn.dataset.value !== "both";
      updateDeviceLabel();
    }));

    $$("#f-channel_mode button").forEach((btn) => btn.addEventListener("click", () => {
      $$("#f-channel_mode button").forEach((b) => b.classList.toggle("active", b === btn));
      S.settings.channel_mode = btn.dataset.value;
      updateDeviceLabel();
    }));

    $$("#f-accent .sw").forEach((btn) => btn.addEventListener("click", () => {
      $$("#f-accent .sw").forEach((b) => b.classList.toggle("active", b === btn));
      document.documentElement.dataset.accent = btn.dataset.value;
      S.settings.accent = btn.dataset.value;
    }));

    ["gain_db", "vad_threshold", "end_silence_ms", "min_speech_ms", "max_segment_s", "partial_interval_ms",
      "llm_temperature", "llm_debounce_ms", "llm_context_lines", "font_scale"].forEach((name) => {
      const node = $("#f-" + name);
      if (node) node.addEventListener("input", () => {
        updateRangeLabels();
        if (name === "font_scale") document.documentElement.style.setProperty("--fs", node.value);
      });
    });

    const presetSel = $("#f-llm_preset");
    if (presetSel) presetSel.addEventListener("change", () => {
      const preset = (S.settings.llm_presets || []).find((p) => p.id === presetSel.value);
      if (!preset) return;
      const base = $("#f-llm_base_url");
      const model = $("#f-llm_model");
      if (base) base.value = preset.base_url;
      if (model) model.value = preset.model;
    });
    bindRegistryUi();

    document.addEventListener("keydown", (evt) => {
      if ((evt.ctrlKey || evt.metaKey) && evt.key === " ") {
        evt.preventDefault();
        ask(null);
      }
      if ((evt.ctrlKey || evt.metaKey) && evt.key === ",") {
        evt.preventDefault();
        openDrawer(!el.drawer.classList.contains("open"));
      }
      if (evt.key === "Escape") openDrawer(false);
    });

    $$("[data-demo]").forEach((btn) => btn.addEventListener("click", async () => {
      openDrawer(false);
      try {
        const resp = await post("/api/simulate", { lang: btn.dataset.demo });
        if (!resp.ok) toast(resp.error || "Demo non disponibile", "err");
      } catch (err) {
        toast(err.message, "err");
      }
    }));

    setupSplitter();
    initRemoveKeyButton();
  }

  function initRemoveKeyButton() {
    const hint = $("#key-hint");
    if (!hint) return;
    const btn = document.createElement("button");
    btn.className = "btn tiny";
    btn.textContent = S.lang === "en" ? "Remove" : "Rimuovi";
    btn.style.marginTop = "6px";
    btn.style.alignSelf = "flex-start";
    btn.addEventListener("click", removeKey);
    hint.insertAdjacentElement("afterend", btn);
  }

  function openDrawer(open, tab) {
    el.drawer.classList.toggle("open", open);
    el.drawer.inert = !open;
    el.drawer.setAttribute("aria-hidden", open ? "false" : "true");
    if (!open && document.activeElement && el.drawer.contains(document.activeElement)) {
      document.activeElement.blur();
    }
    el.backdrop.hidden = false;
    requestAnimationFrame(() => el.backdrop.classList.toggle("show", open));
    if (!open) setTimeout(() => { el.backdrop.hidden = true; }, 260);
    if (open && tab) {
      const btn = $(`#tabs .tab[data-tab="${tab}"]`);
      if (btn) btn.click();
    }
  }

  function setupSplitter() {
    const splitter = $("#splitter");
    let dragging = false;
    const onMove = (evt) => {
      if (!dragging) return;
      const rect = el.workspace.getBoundingClientRect();
      const pct = Math.min(75, Math.max(30, ((evt.clientX - rect.left) / rect.width) * 100));
      el.workspace.style.gridTemplateColumns = `${pct}% 7px minmax(0, 1fr)`;
      S.splitPct = Math.round(pct);
    };
    splitter.addEventListener("pointerdown", (evt) => {
      dragging = true;
      splitter.classList.add("dragging");
      splitter.setPointerCapture(evt.pointerId);
    });
    splitter.addEventListener("pointermove", onMove);
    splitter.addEventListener("pointerup", async () => {
      if (!dragging) return;
      dragging = false;
      splitter.classList.remove("dragging");
      if (S.splitPct) {
        S.settings.split_pct = S.splitPct;
        try { await post("/api/settings", { split_pct: S.splitPct }); } catch (_) {}
      }
    });
    splitter.addEventListener("pointercancel", () => { dragging = false; splitter.classList.remove("dragging"); });
  }
})();
