from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

import copilot.config as config_module
from copilot import server as srv
from copilot.config import DEFAULT_MODEL


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(config_module, "CONFIG_PATH", tmp_path / "config.json")
    monkeypatch.setattr(config_module, "SECRETS_PATH", tmp_path / "secrets.json")
    with TestClient(srv.app) as c:
        yield c


def test_health_and_index(client):
    health = client.get("/api/health")
    assert health.status_code == 200
    assert health.json()["ok"] is True
    page = client.get("/")
    assert page.status_code == 200
    assert "Copilota" in page.text
    assert "Impostazioni" in page.text


def test_state_contains_devices_and_settings(client):
    data = client.get("/api/state").json()
    assert data["type"] == "snapshot"
    assert "devices" in data and "inputs" in data["devices"]
    assert data["settings"]["has_api_key"] in (True, False)
    assert "api_key" not in data["settings"]


def test_settings_update_is_validated_and_masked(client):
    resp = client.post(
        "/api/settings",
        json={"ui_language": "en", "end_silence_ms": 9999, "llm_api_key": "sk-test-1234"},
    )
    assert resp.status_code == 200
    settings = resp.json()["settings"]
    assert settings["ui_language"] == "en"
    assert settings["end_silence_ms"] == 2000
    assert settings["has_api_key"] is True
    assert "sk-test-1234" not in resp.text

    state = client.get("/api/state").json()
    assert state["settings"]["has_api_key"] is True
    assert "sk-test-1234" not in str(state)


def test_docs_endpoint_indexes_custom_folder(client, tmp_path):
    docs = tmp_path / "kb"
    docs.mkdir()
    (docs / "rimborsi.md").write_text(
        "# Rimborsi\n\n" + "Il rimborso arriva entro 14 giorni lavorativi dalla ricezione. " * 6,
        encoding="utf-8",
    )
    resp = client.post("/api/settings", json={"docs_folder": str(docs), "docs_enabled": True, "docs_top_k": 3})
    assert resp.status_code == 200
    assert resp.json()["settings"]["docs_folder_resolved"].endswith("kb")

    data = client.get("/api/docs").json()
    assert data["files"] == 1
    assert data["chunks"] >= 1
    assert data["folder"].endswith("kb")

    again = client.post("/api/docs/reindex").json()
    assert again["ok"] is True
    assert again["docs"]["files"] == 1

    state = client.get("/api/state").json()
    assert state["docs"]["files"] == 1
    assert state["web"]["mode"] in {"off", "fallback", "always"}
    assert "docs_top_k" in state["settings"]


def test_ask_produces_suggestion(client, monkeypatch):
    class NoWeb:
        configured = False

        async def search(self, *args, **kwargs):
            raise AssertionError("la ricerca web non deve partire senza chiavi")

    monkeypatch.setattr(srv.state, "web", NoWeb())
    monkeypatch.setattr(srv.state.settings, "api_key", "")
    resp = client.post("/api/ask", json={"question": "Quanto dura la garanzia?"})
    assert resp.status_code == 200

    data = {}
    for _ in range(80):
        data = client.get("/api/state").json()
        if data.get("suggestions"):
            break
        time.sleep(0.1)
    assert data.get("suggestions"), "il suggerimento manuale deve essere prodotto"
    last = data["suggestions"][-1]
    assert last["text"]
    assert last["demo"] is True
    assert last["error"] is None


def test_web_keys_are_masked(client):
    resp = client.post(
        "/api/settings",
        json={"tavily_api_key": "tvly-secret-9999", "brave_api_key": "brave-secret-8888"},
    )
    body = resp.text
    assert resp.status_code == 200
    assert "tvly-secret-9999" not in body
    assert "brave-secret-8888" not in body
    settings = resp.json()["settings"]
    assert settings["has_tavily_key"] is True
    assert settings["has_brave_key"] is True
    assert settings["tavily_key_hint"].endswith("9999")
    assert "tavily_api_key" not in settings


def test_web_test_endpoint(client, monkeypatch):
    from copilot.websearch import WebOutcome, WebResult

    class Dummy:
        configured = True

        async def search(self, query, max_results=4):
            return WebOutcome(
                results=[WebResult("Doc", "https://example.it/doc", "estratto", "tavily")],
                provider="tavily",
                elapsed_ms=12,
            )

    monkeypatch.setattr(srv.state, "web", Dummy())
    data = client.post("/api/web/test", json={"query": "rimborsi"}).json()
    assert data["ok"] is True
    assert data["provider"] == "tavily"
    assert data["results"][0]["url"] == "https://example.it/doc"


def test_settings_reset(client):
    client.post("/api/settings", json={"ui_language": "en", "model": "tiny"})
    resp = client.post("/api/settings/reset")
    assert resp.status_code == 200
    assert resp.json()["settings"]["model"] == DEFAULT_MODEL
    assert resp.json()["settings"]["ui_language"] == "it"


def test_registry_endpoints_crud(client):
    data = client.get("/api/registry").json()
    assert data["ok"] is True
    assert data["registry"]["active_model"].startswith("kilo/")
    assert data["llm"]["provider"] == "kilo"

    resp = client.post(
        "/api/registry/providers",
        json={
            "id": "dummy",
            "label": "Dummy",
            "protocol": "openai",
            "base_url": "http://127.0.0.1:9/v1",
            "needs_key": False,
            "api_key": "sk-dummy-1234",
        },
    )
    assert resp.status_code == 200
    assert "sk-dummy-1234" not in resp.text
    provider = next(p for p in resp.json()["registry"]["providers"] if p["id"] == "dummy")
    assert provider["has_key"] is True
    assert provider["key_hint"].endswith("1234")

    model = client.post(
        "/api/registry/models",
        json={"id": "m1", "label": "M1", "provider": "dummy", "reasoning": "off"},
    )
    assert model.status_code == 200
    assert model.json()["model"]["key"] == "dummy/m1"

    active = client.post("/api/registry/active", json={"model_key": "dummy/m1"})
    assert active.status_code == 200
    assert active.json()["registry"]["active_model"] == "dummy/m1"

    deleted = client.post("/api/registry/models/delete", json={"key": "dummy/m1"})
    assert deleted.status_code == 200
    assert deleted.json()["registry"]["active_model"] != "dummy/m1"

    removed = client.delete("/api/registry/providers/dummy")
    assert removed.status_code == 200
    assert all(p["id"] != "dummy" for p in removed.json()["registry"]["providers"])



def test_registry_rejects_invalid_provider(client):
    resp = client.post("/api/registry/providers", json={"label": "X", "base_url": ""})
    assert resp.status_code == 400
    assert resp.json()["ok"] is False


def test_two_phase_answer_marks_correction(client, monkeypatch):
    from copilot.deepfetch import FetchedPage, FetchOutcome
    from copilot.websearch import WebOutcome, WebResult

    class DummyWeb:
        configured = True

        async def search(self, query, max_results=4):
            return WebOutcome(
                results=[WebResult("Resi", "https://example.it/resi", "entro 30 giorni", "tavily")],
                provider="tavily",
                elapsed_ms=11,
            )

    class DummyDeep:
        async def fetch(self, urls, limit=3):
            return FetchOutcome(
                pages=[
                    FetchedPage(
                        url=urls[0],
                        title="Resi",
                        text="Il rimborso arriva entro trenta giorni dalla ricezione del reso.",
                        chars=63,
                        elapsed_ms=9,
                    )
                ],
                elapsed_ms=9,
            )

    calls = {"n": 0}

    async def fake_stream(settings, messages, provider=None, model=None, api_key=None):
        calls["n"] += 1
        if calls["n"] == 1:
            yield "COSA DIRE: Rimborso entro 14 giorni."
        else:
            yield "COSA DIRE: Rimborso entro 30 giorni dalla ricezione."

    monkeypatch.setattr(srv.state, "web", DummyWeb())
    monkeypatch.setattr(srv.state, "deep", DummyDeep())
    monkeypatch.setattr(srv.state.llm, "stream", fake_stream)
    monkeypatch.setattr(srv.state.settings, "api_key", "sk-test-1234")
    monkeypatch.setattr(srv.state.settings, "deep_fetch_enabled", True)
    monkeypatch.setattr(srv.state.settings, "web_fast_answer", True)

    assert client.post("/api/ask", json={"question": "xyzzy plugh teletrasporto"}).status_code == 200

    suggestions = []
    for _ in range(120):
        suggestions = client.get("/api/state").json()["suggestions"]
        if any(s.get("phase") == "verified" for s in suggestions):
            break
        time.sleep(0.1)

    phases = [s.get("phase") for s in suggestions]
    assert "draft" in phases, phases
    assert "verified" in phases, phases
    draft = next(s for s in suggestions if s["phase"] == "draft")
    verified = next(s for s in suggestions if s["phase"] == "verified")
    assert draft["verification_pending"] is True
    assert verified["revises"] == draft["id"]
    assert verified["changed"] is True
    assert verified["verification"]["pages"] == 1


def test_websocket_snapshot(client):
    with client.websocket_connect("/ws") as ws:
        snapshot = ws.receive_json()
        assert snapshot["type"] == "snapshot"
        ws.send_text("ping")
        pong = ws.receive_json()
        assert pong["type"] in {"pong", "status", "state"}


def test_ask_without_transcript_is_noop(client):
    resp = client.post("/api/ask", json={"question": None})
    assert resp.status_code == 200


def test_stop_when_idle(client):
    assert client.post("/api/stop").json()["ok"] is True
