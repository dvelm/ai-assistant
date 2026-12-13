from __future__ import annotations

from pathlib import Path

import pytest

from copilot import asr_models
from copilot.config import DEFAULT_MODEL, MODEL_CHOICES, Settings, coerce_settings


def test_catalog_has_one_recommended_default():
    recommended = [m for m in asr_models.CATALOG if m.recommended]
    assert len(recommended) == 1
    assert DEFAULT_MODEL == recommended[0].id
    assert Settings().model == DEFAULT_MODEL


def test_every_model_has_size_and_tag():
    for model in asr_models.CATALOG:
        assert model.size_mb > 0, model.id
        assert model.note_it and model.note_en, model.id
        assert model.rt_factor, model.id
        assert model.engine in {asr_models.ENGINE_WHISPER, asr_models.ENGINE_COHERE}


def test_unknown_model_falls_back_to_default():
    s = coerce_settings({"model": "modello-inventato"})
    assert s.model == DEFAULT_MODEL
    assert set(MODEL_CHOICES) == {m.id for m in asr_models.CATALOG}


def test_public_settings_carry_model_tags():
    data = Settings().to_public()
    rows = {m["id"]: m for m in data["asr_models"]}
    assert rows[DEFAULT_MODEL]["recommended"] is True
    assert rows["cohere-2b"]["size_mb"] > rows[DEFAULT_MODEL]["size_mb"]
    assert data["model_tag"]["id"] == DEFAULT_MODEL


def test_is_downloaded_sees_whisper_snapshot(tmp_path: Path):
    snap = tmp_path / "models--Systran--faster-whisper-small" / "snapshots" / "abc"
    snap.mkdir(parents=True)
    (snap / "model.bin").write_bytes(b"x")
    assert asr_models.is_downloaded("small", tmp_path) is True
    assert asr_models.is_downloaded("base", tmp_path) is False


def test_models_status_marks_catalog_rows(tmp_path: Path):
    from copilot.asr import AsrEngine

    engine = AsrEngine(models_dir=tmp_path)
    rows = engine.models_status()
    assert [r["id"] for r in rows] == list(asr_models.MODEL_IDS)
    assert any(r["recommended"] for r in rows)
    assert all(
        r["downloaded"] == asr_models.is_downloaded(r["id"], tmp_path) for r in rows
    )


@pytest.mark.parametrize("model_id", [m.id for m in asr_models.CATALOG])
def test_expected_tail_matches_engine_key(model_id):
    from copilot.asr import AsrEngine

    engine = AsrEngine(models_dir=None)
    settings = Settings()
    settings.model = model_id
    settings.cpu_threads = 2
    tail = engine._expected_tail(asr_models.get(model_id), settings)
    assert tail[0] in {asr_models.ENGINE_WHISPER, asr_models.ENGINE_COHERE}
