from __future__ import annotations

import json

import pytest

from copilot.providers import (
    DEFAULT_ACTIVE,
    Provider,
    Registry,
    default_registry,
    load_keys,
    load_registry,
    mask,
    save_key,
    save_registry,
    slug,
)


def test_default_registry_has_kilo_nemotron_free():
    registry = default_registry()
    entry = registry.active()
    assert entry is not None
    assert entry.key == DEFAULT_ACTIVE
    assert entry.provider == "kilo"
    assert entry.reasoning == "off"
    assert entry.free is True
    provider = registry.provider("kilo")
    assert provider is not None
    assert provider.base_url == "https://ai-gateway.kilo.ai/api/v1"
    assert provider.protocol == "openai"
    assert provider.supports_reasoning_toggle is True


def test_slug_normalizes_names():
    assert slug("My Provider!!") == "my-provider"
    assert slug("  ") == ""


def test_roundtrip_providers_models_and_active(tmp_path):
    path = tmp_path / "providers.json"
    registry = default_registry()
    registry.upsert_provider(
        {"id": "local-x", "label": "Local X", "protocol": "anthropic", "base_url": "http://x:1"}
    )
    registry.upsert_model(
        {"id": "m1", "label": "M1", "provider": "local-x", "reasoning": "on", "free": True}
    )
    registry.set_active("local-x/m1")
    save_registry(registry, path)

    loaded = load_registry(path)
    assert loaded.active_model == "local-x/m1"
    assert loaded.provider("local-x").protocol == "anthropic"
    assert loaded.model("local-x/m1").reasoning == "on"


def test_missing_registry_falls_back_to_defaults(tmp_path):
    loaded = load_registry(tmp_path / "nope.json")
    assert loaded.active().key == DEFAULT_ACTIVE


def test_upsert_provider_validates_fields():
    registry = default_registry()
    with pytest.raises(ValueError):
        registry.upsert_provider({"label": "", "base_url": "http://x"})
    with pytest.raises(ValueError):
        registry.upsert_provider({"label": "X", "base_url": ""})
    with pytest.raises(ValueError):
        registry.upsert_provider({"label": "X", "base_url": "http://x", "protocol": "soap"})


def test_delete_model_and_provider_reassign_active():
    registry = default_registry()
    registry.set_active("kilo/nvidia/nemotron-3.5-super-vl:free")
    registry.delete_model("kilo/nvidia/nemotron-3.5-super-vl:free")
    assert registry.active_model != "kilo/nvidia/nemotron-3.5-super-vl:free"
    assert registry.active() is not None

    registry2 = default_registry()
    registry2.delete_provider("kilo")
    assert registry2.provider("kilo") is None
    assert all(m.provider != "kilo" for m in registry2.models)
    assert registry2.active() is not None


def test_cannot_delete_last_model():
    registry = Registry(providers=[Provider(id="p", label="P", base_url="http://x")],
                        models=[], active_model="")
    registry.upsert_model({"id": "only", "label": "Only", "provider": "p"})
    with pytest.raises(ValueError):
        registry.delete_model("p/only")


def test_public_payload_masks_keys():
    registry = default_registry()
    public = registry.public({"kilo": "kl-super-secret-1234"})
    kilo = next(p for p in public["providers"] if p["id"] == "kilo")
    assert kilo["has_key"] is True
    assert kilo["key_hint"].endswith("1234")
    assert "kl-super-secret" not in json.dumps(public)
    assert public["active"]["key"] == DEFAULT_ACTIVE
    assert "api_key" not in public["active"]


def test_mask_short_and_empty():
    assert mask("") == ""
    assert mask("abc") == ""
    assert mask("abcdef") == "••••••••cdef"


def test_keys_are_stored_separately(tmp_path):
    config = tmp_path / "config.json"
    secrets = tmp_path / "secrets.json"
    config.write_text("{}", encoding="utf-8")
    save_key("kilo", "kl-123456", secrets)
    assert load_keys(secrets)["kilo"] == "kl-123456"
    save_key("kilo", "", secrets)
    assert "kilo" not in load_keys(secrets)
