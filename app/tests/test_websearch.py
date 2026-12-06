from __future__ import annotations

import asyncio

import httpx

from copilot.websearch import WebSearch


def _run(coro):
    return asyncio.run(coro)


def test_tavily_is_used_first():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        assert request.method == "POST"
        body = request.read().decode("utf-8")
        assert "quanto costa" in body
        return httpx.Response(
            200,
            json={
                "results": [
                    {
                        "title": "Prezzi ufficiali",
                        "url": "https://example.com/prezzi",
                        "content": "<b>Il piano base costa 9 euro</b> al mese.",
                    }
                ]
            },
        )

    ws = WebSearch("tvly-test", "brave-test", transport=httpx.MockTransport(handler))
    outcome = _run(ws.search("quanto costa il piano", max_results=3))
    assert outcome.provider == "tavily"
    assert len(seen) == 1
    assert "api.tavily.com" in seen[0]
    assert outcome.results[0].url == "https://example.com/prezzi"
    assert outcome.results[0].title == "Prezzi ufficiali"
    assert "<b>" not in outcome.results[0].snippet
    assert "9 euro" in outcome.results[0].snippet
    assert outcome.errors == []


def test_falls_back_to_brave_when_tavily_fails():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.url.host)
        if "tavily" in request.url.host:
            return httpx.Response(500, text="boom")
        assert request.method == "GET"
        assert request.headers["x-subscription-token"] == "brave-test"
        return httpx.Response(
            200,
            json={
                "web": {
                    "results": [
                        {
                            "title": "Documentazione",
                            "url": "https://example.org/doc",
                            "description": "La procedura completa è nella guida.",
                        }
                    ]
                }
            },
        )

    ws = WebSearch("tvly-test", "brave-test", transport=httpx.MockTransport(handler))
    outcome = _run(ws.search("procedura reso", max_results=3))
    assert outcome.provider == "brave"
    assert calls == ["api.tavily.com", "api.search.brave.com"]
    assert outcome.results[0].provider == "brave"
    assert outcome.results[0].url == "https://example.org/doc"
    assert any("tavily" in err for err in outcome.errors)
    assert outcome.elapsed_ms >= 0


def test_brave_only_when_tavily_key_missing():
    def handler(request: httpx.Request) -> httpx.Response:
        assert "brave" in request.url.host
        return httpx.Response(200, json={"web": {"results": [{"title": "X", "url": "https://x.it"}]}})

    ws = WebSearch("", "brave-only", transport=httpx.MockTransport(handler))
    outcome = _run(ws.search("test"))
    assert outcome.provider == "brave"
    assert outcome.errors == []


def test_empty_results_fall_through_to_next_provider():
    def handler(request: httpx.Request) -> httpx.Response:
        if "tavily" in request.url.host:
            return httpx.Response(200, json={"results": []})
        return httpx.Response(200, json={"web": {"results": []}})

    ws = WebSearch("tvly-test", "brave-test", transport=httpx.MockTransport(handler))
    outcome = _run(ws.search("argomento inesistente"))
    assert outcome.results == []
    assert outcome.provider == ""
    assert len(outcome.errors) == 2


def test_without_keys_returns_readable_error():
    ws = WebSearch("", "")
    outcome = _run(ws.search("ciao"))
    assert ws.configured is False
    assert outcome.results == []
    assert "nessuna chiave" in outcome.errors[0]


def test_empty_query_is_rejected():
    ws = WebSearch("k", "b")
    outcome = _run(ws.search("   "))
    assert "query vuota" in outcome.errors[0]
