from __future__ import annotations

import time

import pytest

from copilot.asr import AsrEngine
from copilot.config import MODELS_DIR
from copilot.stream import StreamingPipeline

from conftest import FIXTURES


@pytest.mark.slow
def test_pipeline_produces_partials_and_finals(settings):
    events: list[dict] = []
    finals: list[dict] = []
    asr = AsrEngine(models_dir=MODELS_DIR)
    pipeline = StreamingPipeline(
        asr,
        settings,
        emit=events.append,
        on_final=finals.append,
        models_dir=MODELS_DIR,
    )
    pipeline.source_label = "mic"
    pipeline.configure(settings)
    pipeline.start()
    try:
        pipeline.feed_wav(FIXTURES / "it_question.wav", speed=8.0, realtime=True)
        time.sleep(1.8)
    finally:
        pipeline.stop()

    kinds = [e["type"] for e in events]
    print("\neventi:", {k: kinds.count(k) for k in set(kinds)})

    assert "final" in kinds, kinds
    assert finals, "nessun finale emesso"
    text = " ".join(f["text"] for f in finals).lower()
    print("testo:", text)
    assert any(word in text for word in ("ordine", "scarpe", "arrivat", "controllare", "numero")), text

    final_events = [e for e in events if e["type"] == "final"]
    assert final_events[0]["latency_ms"] >= 0
    assert final_events[0]["duration_s"] > 0.5
    assert pipeline.stats["segments"] == len(final_events)
    assert pipeline.stats["words"] > 0


@pytest.mark.slow
def test_realtime_latency_budget(settings, it_wav):
    """A velocità reale il finale deve arrivare entro ~3 s dall'ultima parola."""
    events: list[dict] = []
    asr = AsrEngine(models_dir=MODELS_DIR)
    pipeline = StreamingPipeline(asr, settings, emit=events.append, models_dir=MODELS_DIR)
    pipeline.configure(settings)
    pipeline.start()
    try:
        pipeline.feed_wav(FIXTURES / "it_question.wav", speed=1.0, realtime=True)
        time.sleep(1.5)
    finally:
        pipeline.stop()

    finals = [e for e in events if e["type"] == "final"]
    assert finals, "nessun finale a velocità reale"
    worst = max(f["latency_ms"] for f in finals)
    print(f"\nlatenza finale a velocità reale: {worst} ms")
    assert worst < 3500, f"latenza {worst} ms oltre il budget"


@pytest.mark.slow
def test_pipeline_reset_between_turns(settings, en_wav):
    events: list[dict] = []
    asr = AsrEngine(models_dir=MODELS_DIR)
    pipeline = StreamingPipeline(asr, settings, emit=events.append, models_dir=MODELS_DIR)
    pipeline.configure(settings)
    pipeline.start()
    try:
        pipeline.feed_wav(FIXTURES / "en_question.wav", speed=6.0, realtime=True)
        time.sleep(1.5)
    finally:
        pipeline.stop()

    finals = [e for e in events if e["type"] == "final"]
    assert finals
    joined = " ".join(f["text"] for f in finals).lower()
    assert any(w in joined for w in ("charged", "invoice", "refund", "subscription")), joined
