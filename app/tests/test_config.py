from __future__ import annotations

import json

from copilot.config import (
    DEFAULT_MODEL,
    Settings,
    clear_api_key,
    coerce_settings,
    load_settings,
    save_settings,
)


def test_roundtrip_and_secret_isolation(tmp_path):
    path = tmp_path / "config.json"
    s = Settings()
    s.model = "base"
    s.language = "en"
    s.api_key = "sk-test-abcd1234"
    save_settings(s, path)

    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["model"] == "base"
    assert "api_key" not in raw

    sidecar = json.loads((tmp_path / "secrets.json").read_text(encoding="utf-8"))
    assert sidecar["llm_api_key"].startswith("sk-test")

    loaded = load_settings(path)
    # load_settings() legge il sidecar accanto al config passato
    assert loaded.model == "base"
    assert loaded.api_key.startswith("sk-test")
    assert loaded.to_public()["has_api_key"] is True


def test_public_payload_never_contains_key():
    s = Settings()
    s.api_key = "sk-super-secret-9999"
    public = s.to_public()
    assert "api_key" not in public
    assert public["api_key_hint"].endswith("9999")
    assert "sk-super-secret" not in json.dumps(public)


def test_clamps_and_types():
    s = coerce_settings(
        {
            "end_silence_ms": 99999,
            "min_speech_ms": 1,
            "vad_threshold": 2.5,
            "model": "not-a-model",
            "language": "de",
            "source": "telepathy",
            "cpu_threads": 0,
            "beam_final": 99,
            "font_scale": 9,
        }
    )
    assert s.end_silence_ms == 2000
    assert s.min_speech_ms == 80
    assert s.vad_threshold == 0.95
    assert s.model == DEFAULT_MODEL
    assert s.language == "it"
    assert s.source == "mic"
    assert s.cpu_threads == 1
    assert s.beam_final == 5
    assert s.font_scale == 1.4


def test_null_device_resets_selection():
    s = Settings()
    s.input_device = 3
    s.system_device = "sc:speaker"
    s = coerce_settings({"input_device": None, "system_device": ""}, s)
    assert s.input_device is None
    assert s.system_device is None


def test_clear_api_key(tmp_path):
    s = Settings()
    s.api_key = "sk-x"
    clear_api_key(s)
    assert s.api_key == ""


def test_unknown_fields_are_ignored():
    s = coerce_settings({"evil": "value", "model": "tiny"})
    assert s.model == "tiny"
    assert not hasattr(s, "evil")
