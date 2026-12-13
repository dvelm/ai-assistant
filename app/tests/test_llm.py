from __future__ import annotations

import asyncio

import httpx
import pytest

from copilot.llm import (
    CONTEXT_RESERVE_TOKENS,
    DEFAULT_CONTEXT_TOKENS,
    LlmClient,
    LlmError,
    build_compaction_messages,
    build_messages,
    context_budget,
    demo_suggestion,
    estimate_tokens,
    extract_entities,
    is_context_error,
    is_question,
    mechanical_compact,
)


@pytest.mark.parametrize(
    "text,expected",
    [
        ("Potete controllare il mio ordine?", True),
        ("quando arriva il rimborso", True),
        ("Buongiorno, chiamo per un'informazione", False),
        ("Hi, can you check my invoice?", True),
        ("I was charged twice this month.", False),
        ("", False),
    ],
)
def test_is_question(text, expected):
    assert is_question(text) is expected


def test_build_messages_keeps_every_turn(settings):
    settings.llm_context_lines = 3
    lines = [{"t": i * 10, "speaker": "Cliente", "text": f"frase {i}"} for i in range(10)]
    messages = build_messages(settings, lines, question="Cosa rispondo?")
    assert messages[0]["role"] == "system"
    user = messages[1]["content"]
    assert "frase 9" in user
    assert "frase 0" in user
    assert "dall'inizio della chiamata" in user
    assert "Cosa rispondo?" in user
    assert "Rispondi in italiano" in user


def test_build_messages_with_summary_and_answers(settings):
    settings.llm_context_lines = 2
    lines = [{"t": i, "speaker": "Cliente", "text": f"frase {i}"} for i in range(6)]
    messages = build_messages(
        settings,
        lines,
        summary="- cliente Anna, ordine 48213 in verifica",
        context_from=2,
        answers=[
            {
                "question": "dov'è il mio ordine?",
                "text": "COSA DIRE: verifico subito\nCOSA FARE:\n1. apri la pratica\n2. rispondi",
            }
        ],
    )
    user = messages[1]["content"]
    assert "CONTESTO COMPATTATO" in user and "48213" in user
    assert "frase 5" in user and "frase 2" in user
    assert "frase 0" not in user and "frase 1" not in user
    assert "RISPOSTE GIÀ DATE" in user and "COSA FARE" in user


def test_context_helpers(settings):
    assert estimate_tokens("a" * 350) == 101
    assert is_context_error("HTTP 400: maximum context length is 8192 tokens") is True
    assert is_context_error("quota superata") is False

    class Model:
        context_length = 8000
        max_tokens = 500

    assert context_budget(settings, Model()) == 8000 - 500 - CONTEXT_RESERVE_TOKENS
    settings.llm_max_tokens = 300
    assert context_budget(settings, None) == DEFAULT_CONTEXT_TOKENS - 300 - CONTEXT_RESERVE_TOKENS


def test_compaction_prompt_and_mechanical_fallback():
    messages = build_compaction_messages(
        None,
        "- riassunto vecchio",
        [{"t": 3, "speaker": "Cliente", "text": "ordine 48213"}],
        [{"text": "risposta già data"}],
    )
    user = messages[1]["content"]
    assert "riassunto vecchio" in user and "ordine 48213" in user
    assert "risposta già data" in user

    merged = mechanical_compact(
        "",
        [{"t": 5, "speaker": "Cliente", "text": "ordine 48213"}],
        [{"text": "apri la pratica 99"}],
        limit_chars=500,
    )
    assert "48213" in merged and "Risposta già data" in merged


def test_build_messages_includes_docs_and_web(settings):
    messages = build_messages(
        settings,
        [{"t": 1, "speaker": "Cliente", "text": "quanto dura la garanzia"}],
        docs=[
            {
                "title": "Garanzia",
                "path": r"C:\\app\\docs\\garanzia.md",
                "text": "La garanzia legale dura 24 mesi dalla consegna.",
                "page": None,
            }
        ],
        web=[{"title": "Normativa", "url": "https://example.it/legge", "snippet": "24 mesi per legge"}],
    )
    user = messages[1]["content"]
    assert "FONTI INTERNE" in user and "[D1]" in user
    assert "garanzia.md" in user and "24 mesi" in user
    assert "RISULTATI WEB" in user and "[W1]" in user and "https://example.it/legge" in user
    assert "REGOLE DI FONTE" in user and "NON SO" in user


def test_build_messages_without_sources_has_no_source_rules(settings):
    user = build_messages(settings, [{"t": 1, "speaker": "Cliente", "text": "ciao"}])[1]["content"]
    assert "FONTI INTERNE" not in user
    assert "RISULTATI WEB" not in user


def test_build_messages_english(settings):
    settings.language = "en"
    messages = build_messages(settings, [{"t": 1, "speaker": "Caller", "text": "hello"}])
    assert "English" in messages[1]["content"]


def test_parse_sse_line():
    line = 'data: {"choices":[{"delta":{"content":"ciao"}}]}'
    assert LlmClient._parse_line(line) == "ciao"
    assert LlmClient._parse_line("data: [DONE]") is None
    assert LlmClient._parse_line("") is None
    assert LlmClient._parse_line(": keepalive") is None
    with pytest.raises(LlmError):
        LlmClient._parse_line('data: {"error":{"message":"quota"}}')


def test_stream_through_mock_transport(settings):
    body = (
        b'data: {"choices":[{"delta":{"content":"Cosa"}}]}\n\n'
        b'data: {"choices":[{"delta":{"content":" dire"}}]}\n\n'
        b"data: [DONE]\n\n"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path.endswith("/chat/completions")
        assert request.headers["authorization"] == "Bearer sk-test"
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    settings.api_key = "sk-test"
    client = LlmClient(transport=httpx.MockTransport(handler))

    async def collect():
        return [tok async for tok in client.stream(settings, [{"role": "user", "content": "x"}])]

    assert asyncio.run(collect()) == ["Cosa", " dire"]


def test_stream_http_error_becomes_readable(settings):
    settings.api_key = "sk-test"
    client = LlmClient(transport=httpx.MockTransport(lambda req: httpx.Response(401, json={"error": "nope"})))

    async def collect():
        return [tok async for tok in client.stream(settings, [{"role": "user", "content": "x"}])]

    with pytest.raises(LlmError) as exc:
        asyncio.run(collect())
    assert "401" in str(exc.value)


def test_stream_without_key_is_blocked(settings):
    settings.api_key = ""
    settings.llm_base_url = "https://api.openai.com/v1"
    client = LlmClient()

    async def collect():
        return [tok async for tok in client.stream(settings, [{"role": "user", "content": "x"}])]

    with pytest.raises(LlmError):
        asyncio.run(collect())


def test_local_llm_does_not_need_key(settings):
    settings.api_key = ""
    settings.llm_base_url = "http://127.0.0.1:11434/v1"
    body = b'data: {"choices":[{"delta":{"content":"ok"}}]}\n\n'
    client = LlmClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, content=body)))

    async def collect():
        return [tok async for tok in client.stream(settings, [{"role": "user", "content": "x"}])]

    assert asyncio.run(collect()) == ["ok"]


def test_build_messages_marks_verified_pages(settings):
    messages = build_messages(
        settings,
        [{"t": 1, "speaker": "Cliente", "text": "rimborso?"}],
        web=[{"title": "Resi", "url": "https://example.it/resi", "snippet": "30 giorni"}],
        verified=[{"title": "Resi", "url": "https://example.it/resi", "text": "Il reso è possibile entro 30 giorni.", "chars": 36}],
    )
    user = messages[1]["content"]
    assert "PAGINE WEB VERIFICATE" in user
    assert "TESTO ESTRATTO DALLA PAGINA" in user
    assert "VERIFICA:" in user
    assert "Il reso è possibile entro 30 giorni." in user


def test_reasoning_toggle_payload(settings):
    from copilot.providers import Provider, default_registry

    registry = default_registry()
    provider = registry.provider("kilo")
    model = registry.model("kilo/nvidia/nemotron-3.5-super-vl:free")
    payload = LlmClient._payload(
        settings,
        [{"role": "user", "content": "x"}],
        "openai",
        model.id,
        300,
        True,
        reasoning=model.reasoning,
        reasoning_supported=provider.supports_reasoning_toggle,
    )
    assert payload["reasoning"] == {"enabled": False}

    payload_on = LlmClient._payload(
        settings, [], "openai", model.id, 300, False, reasoning="on", reasoning_supported=True
    )
    assert payload_on["reasoning"] == {"enabled": True}

    plain = Provider(id="p", label="P", base_url="http://x")
    payload_plain = LlmClient._payload(
        settings, [], "openai", "m", 10, False, reasoning="off", reasoning_supported=plain.supports_reasoning_toggle
    )
    assert "reasoning" not in payload_plain


def test_anthropic_protocol_stream(settings):
    from copilot.providers import ModelEntry, Provider

    body = (
        b'event: content_block_delta\n'
        b'data: {"type":"content_block_delta","delta":{"type":"text_delta","text":"Ciao"}}\n\n'
        b'data: {"type":"message_stop"}\n\n'
    )
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["key"] = request.headers.get("x-api-key")
        seen["version"] = request.headers.get("anthropic-version")
        seen["body"] = request.content.decode()
        return httpx.Response(200, content=body, headers={"content-type": "text/event-stream"})

    settings.api_key = ""
    provider = Provider(id="a", label="A", protocol="anthropic", base_url="https://api.anthropic.com")
    model = ModelEntry(id="claude-x", label="Claude", provider="a")
    client = LlmClient(transport=httpx.MockTransport(handler))

    async def collect():
        return [tok async for tok in client.stream(settings, [
            {"role": "system", "content": "sys"},
            {"role": "user", "content": "x"},
        ], provider=provider, model=model, api_key="sk-ant")]

    assert asyncio.run(collect()) == ["Ciao"]
    assert seen["path"].endswith("/messages")
    assert seen["key"] == "sk-ant"
    assert seen["version"] == "2023-06-01"
    assert '"system":"sys"' in seen["body"].replace(" ", "")
    assert '"stream":true' in seen["body"].replace(" ", "")


def test_anthropic_error_event_raises(settings):
    from copilot.providers import ModelEntry, Provider

    body = b'data: {"type":"error","error":{"message":"quota"}}\n\n'
    provider = Provider(id="a", label="A", protocol="anthropic", base_url="https://api.anthropic.com")
    model = ModelEntry(id="claude-x", label="Claude", provider="a")
    client = LlmClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=body)))

    async def collect():
        return [tok async for tok in client.stream(
            settings, [{"role": "user", "content": "x"}], provider=provider, model=model, api_key="k"
        )]

    with pytest.raises(LlmError) as exc:
        asyncio.run(collect())
    assert "quota" in str(exc.value)


def test_entities_and_demo():
    text = "Il mio ordine 48213 non arriva, pratica AB-9921"
    entities = extract_entities(text)
    assert any("48213" in e for e in entities)
    demo = demo_suggestion([{"text": text, "speaker": "Cliente"}], "it")
    assert "COSA DIRE" in demo and "DEMO" in demo
    assert "48213" in demo
