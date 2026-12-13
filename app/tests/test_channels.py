from __future__ import annotations

import asyncio
import json
import wave

import numpy as np

from copilot.asr import _correct_terms
from copilot.audio import AudioCapture
from copilot.calllog import CallLog
from copilot.config import Settings, clear_api_key, coerce_settings, load_settings, save_settings
from copilot.recorder import ContinuousRecorder
from copilot.server import AppState, _split_verdict


def test_empty_settings_never_erase_saved_keys(tmp_path):
    path = tmp_path / "config.json"
    seeded = Settings()
    seeded.api_key = "sk-test-123"
    seeded.tavily_key = "tvly-test-456"
    seeded.brave_key = "brave-test-789"
    save_settings(seeded, path)

    # un processo partito prima delle chiavi ha i campi vuoti in memoria
    empty = Settings()
    save_settings(empty, path)

    reloaded = load_settings(path)
    assert reloaded.api_key == "sk-test-123"
    assert reloaded.tavily_key == "tvly-test-456"
    assert reloaded.brave_key == "brave-test-789"
    # il processo in memoria viene guarito dal salvataggio
    assert empty.tavily_key == "tvly-test-456"


def test_explicit_clear_removes_only_the_requested_key(tmp_path):
    path = tmp_path / "config.json"
    seeded = Settings()
    seeded.api_key = "sk-test-123"
    seeded.tavily_key = "tvly-test-456"
    seeded.brave_key = "brave-test-789"
    save_settings(seeded, path)

    save_settings(Settings(), path, clear_keys={"tavily_api_key"})
    reloaded = load_settings(path)
    assert reloaded.tavily_key == ""
    assert reloaded.brave_key == "brave-test-789"
    assert reloaded.api_key == "sk-test-123"


def test_clear_api_key_keeps_search_keys(tmp_path, monkeypatch):
    path = tmp_path / "config.json"
    seeded = Settings()
    seeded.api_key = "sk-test-123"
    seeded.tavily_key = "tvly-test-456"
    save_settings(seeded, path)
    monkeypatch.setattr("copilot.config.CONFIG_PATH", path)

    clear_api_key(seeded)
    reloaded = load_settings(path)
    assert reloaded.api_key == ""
    assert reloaded.tavily_key == "tvly-test-456"


def test_channel_mode_defaults_to_split_and_rejects_unknown():
    assert Settings().channel_mode == "split"
    assert coerce_settings({"channel_mode": "mix"}).channel_mode == "mix"
    assert coerce_settings({"channel_mode": "boh"}).channel_mode == "split"


def test_recording_defaults_are_on():
    settings = Settings()
    assert settings.record_audio is True
    assert settings.call_logs is True
    assert settings.recordings_path.endswith("recordings")
    assert settings.calls_path.endswith("calls")


def test_recorder_writes_a_continuous_wav(tmp_path):
    recorder = ContinuousRecorder(tmp_path, segment_minutes=10)
    recorder.start()
    frame = np.zeros(512, dtype=np.int16)
    for _ in range(10):
        recorder.write("operatore", frame)
    recorder.close()

    status = recorder.status()
    assert status["files"], status
    path = status["files"][0]["path"]
    with wave.open(path, "rb") as handle:
        assert handle.getframerate() == 16000
        assert handle.getnchannels() == 1
        assert handle.getnframes() == 5120


def test_recorder_keeps_the_wav_header_readable_while_recording(tmp_path):
    import time
    from pathlib import Path

    recorder = ContinuousRecorder(tmp_path, segment_minutes=10, header_refresh_s=0.001)
    recorder.start()
    recorder.write("operatore", np.ones(512, dtype=np.int16))
    time.sleep(0.4)

    path = next(Path(recorder.status()["folder"]).glob("*.wav"))
    with wave.open(str(path), "rb") as handle:  # header aggiornato, file ancora aperto
        assert handle.getnframes() == 512
    recorder.close()


def test_recorder_rotates_without_losing_frames(tmp_path):
    recorder = ContinuousRecorder(tmp_path, segment_minutes=0.001)  # 960 campioni
    recorder.start()
    frame = np.ones(512, dtype=np.int16)
    for _ in range(3):
        recorder.write("cliente", frame)
    recorder.close()

    folder = recorder.status()["folder"]
    files = sorted(__import__("pathlib").Path(folder).glob("cliente*.wav"))
    assert len(files) == 2, files
    counts = []
    for path in files:
        with wave.open(str(path), "rb") as handle:
            counts.append(handle.getnframes())
    assert sum(counts) == 1536, counts
    assert sorted(counts) == [512, 1024], counts


def test_call_log_has_timestamps_and_speakers(tmp_path):
    log = CallLog(tmp_path)
    log.start({"sorgente": "both", "canali": "split"})
    log.line({"t": 1000.0, "speaker": "Cliente", "text": "Vorrei un rimborso", "channel": "system"})
    log.line({"t": 1001.0, "speaker": "Operatore", "text": "Verifico subito", "channel": "mic"})
    log.suggestion({"t": 1002.0, "phase": "draft", "text": "COSA DIRE: ...", "sources": [{"title": "Policy"}]})
    log.close({"fine": "2026-12-06 10:00:00"})

    path = log.status()["path"]
    rows = [json.loads(line) for line in open(path, encoding="utf-8")]
    kinds = [row["type"] for row in rows]
    assert kinds == ["call_start", "line", "line", "suggestion", "call_end"]
    assert rows[1]["speaker"] == "Cliente"
    assert len(rows[1]["clock"]) == 8 and rows[1]["clock"].count(":") == 2
    assert rows[1]["ts"] == 1000.0
    markdown = log.status()["markdown"]
    text = open(markdown, encoding="utf-8").read()
    assert "**Cliente**" in text and "**Operatore**" in text
    assert "Vorrei un rimborso" in text


def test_split_capture_routes_channels_without_mixing():
    settings = Settings()
    settings.source = "both"
    settings.channel_mode = "split"
    mixed: list[np.ndarray] = []
    routed: list[tuple[str, np.ndarray]] = []
    capture = AudioCapture(
        settings,
        on_frame=mixed.append,
        on_frame_source=lambda frame, source: routed.append((source, frame)),
    )
    capture._deliver(np.zeros(512, dtype=np.float32), "mic")
    capture._deliver(np.zeros(512, dtype=np.float32), "system")

    assert mixed == []
    assert [source for source, _ in routed] == ["mic", "system"]
    assert all(frame.dtype == np.int16 for _, frame in routed)


def test_single_source_uses_the_mixed_callback():
    settings = Settings()
    settings.source = "mic"
    frames: list[np.ndarray] = []
    capture = AudioCapture(settings, on_frame=frames.append)
    capture._deliver(np.zeros(512, dtype=np.float32), "mic")
    assert len(frames) == 1
    assert frames[0].dtype == np.int16


def test_new_finals_are_queued_while_the_llm_is_busy():
    state = AppState.__new__(AppState)
    state._suggestion_running = False
    state._pending_suggestion = None
    calls: list[tuple[str, str | None]] = []

    async def fake(reason: str, question: str | None) -> None:
        calls.append((reason, question))
        if len(calls) == 1:
            # un finale arriva mentre la ricerca/risposta è in corso
            state._pending_suggestion = {"reason": "turn", "question": None}

    state._run_suggestion_once = fake  # type: ignore[method-assign]
    asyncio.run(state.run_suggestion("question", None))
    assert calls == [("question", None), ("turn", None)]


def test_product_terms_are_corrected_after_decode():
    assert _correct_terms("Oh è pulcare plus!") == "Oh è AppleCare Plus!"
    assert _correct_terms("la apple care copre la batteria") == "la AppleCare copre la batteria"
    assert _correct_terms("micro soft 365") == "Microsoft 365"


def test_verdict_line_is_extracted_and_removed():
    verdict, text = _split_verdict("VERDETTO: CONFERMA\nCOSA DIRE: tutto corretto")
    assert verdict == "conferma"
    assert text == "COSA DIRE: tutto corretto"
    verdict, text = _split_verdict("verdetto: correzione\nCOSA DIRE: il numero giusto è 800 554 533")
    assert verdict == "correzione"
    assert text.startswith("COSA DIRE:")
    assert _split_verdict("COSA DIRE: senza verdetto") == ("", "COSA DIRE: senza verdetto")
