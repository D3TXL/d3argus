"""Chat adapters against recorded-shape HTTP responses. No network, no API keys."""

import asyncio
import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest

from d3argus.providers.anthropic import AnthropicChat
from d3argus.providers.chat import ChatEvent, ChatMessage, ChatRequest
from d3argus.providers.ollama import Ollama
from d3argus.providers.openai import OpenAIChat
from tests.dashboard import fake_ollama_transport

REQUEST = ChatRequest(
    model="claude-opus-5-5",
    system="Use only the audit.",
    messages=(ChatMessage(role="user", content="Explain [F1]."),),
    max_output_tokens=512,
)
KEY = "sk-ant-" + "api03-" + "t" * 40


def run(stream: Any) -> list[ChatEvent]:
    async def collect() -> list[ChatEvent]:
        return [event async for event in stream]

    return asyncio.run(collect())


def sse_body(events: list[dict[str, Any]]) -> bytes:
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode()


def anthropic_events(stop_reason: str = "end_turn") -> list[dict[str, Any]]:
    return [
        {
            "type": "message_start",
            "message": {
                "id": "msg_01",
                "type": "message",
                "role": "assistant",
                "model": "claude-opus-5-5",
                "content": [],
                "stop_reason": None,
                "stop_sequence": None,
                "usage": {"input_tokens": 120, "output_tokens": 1},
            },
        },
        {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}},
        {"type": "content_block_delta", "index": 0, "delta": {"type": "text_delta", "text": "Rot"}},
        {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": "ate it."},
        },
        {"type": "content_block_stop", "index": 0},
        {
            "type": "message_delta",
            "delta": {"stop_reason": stop_reason, "stop_sequence": None},
            "usage": {"output_tokens": 7},
        },
        {"type": "message_stop"},
    ]


def recording(
    handler: Callable[[httpx2.Request], httpx2.Response],
) -> tuple[httpx2.MockTransport, list[httpx2.Request]]:
    seen: list[httpx2.Request] = []

    def wrapped(request: httpx2.Request) -> httpx2.Response:
        seen.append(request)
        return handler(request)

    return httpx2.MockTransport(wrapped), seen


def test_anthropic_streams_text_and_usage() -> None:
    transport, seen = recording(
        lambda r: httpx2.Response(
            200, content=sse_body(anthropic_events()), headers={"content-type": "text/event-stream"}
        )
    )
    events = run(AnthropicChat(KEY, transport).stream(REQUEST))
    assert "".join(e.text for e in events if e.type == "text") == "Rotate it."
    assert events[-1].type == "done"
    assert events[-1].input_tokens == 120
    assert events[-1].output_tokens == 7
    (request,) = seen
    assert request.url.host == "api.anthropic.com"
    # The official SDK sends the key as a bearer token (it used x-api-key before 2.x).
    assert KEY in (request.headers.get("x-api-key"), request.headers.get("authorization", "")[7:])
    assert "anthropic-version" in request.headers
    assert not [h for h in request.headers if h.startswith("x-stainless-")]  # no machine details
    body = json.loads(request.content)
    assert body["model"] == "claude-opus-5-5"
    assert body["system"] == "Use only the audit."
    assert body["fallbacks"] == "default"  # refusals fall back instead of ending the answer
    assert "server-side-fallback" in request.headers.get("anthropic-beta", "")
    assert "tools" not in body  # review roles and chat are tool-less (ADR-0003)


def test_anthropic_refusal_is_reported() -> None:
    transport, _ = recording(
        lambda r: httpx2.Response(
            200,
            content=sse_body(anthropic_events("refusal")),
            headers={"content-type": "text/event-stream"},
        )
    )
    events = run(AnthropicChat(KEY, transport).stream(REQUEST))
    assert events[-1].type == "refusal"


def test_anthropic_models_without_fallbacks_use_the_plain_endpoint() -> None:
    transport, seen = recording(
        lambda r: httpx2.Response(
            200, content=sse_body(anthropic_events()), headers={"content-type": "text/event-stream"}
        )
    )
    request = REQUEST.model_copy(update={"model": "claude-haiku-5-5"})
    run(AnthropicChat(KEY, transport).stream(request))
    assert "fallbacks" not in json.loads(seen[0].content)


def test_anthropic_bad_key_is_an_error_event() -> None:
    error = {
        "type": "error",
        "error": {"type": "authentication_error", "message": "invalid x-api-key"},
    }
    transport, _ = recording(lambda r: httpx2.Response(401, json=error))
    events = run(AnthropicChat(KEY, transport).stream(REQUEST))
    assert [e.type for e in events] == ["error"]
    assert "API key" in events[0].text


def test_anthropic_lists_models_with_the_default_first() -> None:
    page = {
        "data": [
            {
                "type": "model",
                "id": "claude-sonnet-5-5",
                "display_name": "Claude Sonnet 5.5",
                "created_at": "2026-09-01T00:00:00Z",
            },
            {
                "type": "model",
                "id": "claude-opus-5-5",
                "display_name": "Claude Opus 5.5",
                "created_at": "2026-08-01T00:00:00Z",
            },
        ],
        "has_more": False,
        "first_id": "claude-sonnet-5-5",
        "last_id": "claude-opus-5-5",
    }
    transport, _ = recording(lambda r: httpx2.Response(200, json=page))

    async def models() -> list[str]:
        chat = AnthropicChat(KEY, transport)
        try:
            return [m.id for m in await chat.models()]
        finally:
            await chat.aclose()

    assert asyncio.run(models()) == ["claude-opus-5-5", "claude-sonnet-5-5"]


def test_openai_streams_chat_completions() -> None:
    chunks = [
        {"model": "gpt-x", "choices": [{"delta": {"content": "Use "}, "finish_reason": None}]},
        {"model": "gpt-x", "choices": [{"delta": {"content": "HMAC."}, "finish_reason": "stop"}]},
        {"model": "gpt-x", "choices": [], "usage": {"prompt_tokens": 90, "completion_tokens": 4}},
    ]
    body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
    transport, seen = recording(lambda r: httpx2.Response(200, content=body.encode()))
    events = run(OpenAIChat("sk-" + "o" * 40, transport).stream(REQUEST))
    assert "".join(e.text for e in events if e.type == "text") == "Use HMAC."
    assert events[-1].type == "done"
    assert events[-1].input_tokens == 90
    sent = json.loads(seen[0].content)
    assert sent["messages"][0] == {"role": "system", "content": "Use only the audit."}
    assert "tools" not in sent


def test_openai_errors_are_events() -> None:
    transport, _ = recording(lambda r: httpx2.Response(429, json={"error": {"message": "quota"}}))
    events = run(OpenAIChat("sk-" + "o" * 40, transport).stream(REQUEST))
    assert [e.type for e in events] == ["error"]


@pytest.mark.parametrize("model", ["gpt-4o", "o3-mini"])
def test_openai_model_list_keeps_chat_models(model: str) -> None:
    data = {"data": [{"id": model}, {"id": "text-embedding-3-large"}, {"id": "whisper-1"}]}
    transport, _ = recording(lambda r: httpx2.Response(200, json=data))

    async def models() -> list[str]:
        chat = OpenAIChat("sk-" + "o" * 40, transport)
        try:
            return [m.id for m in await chat.models()]
        finally:
            await chat.aclose()

    assert asyncio.run(models()) == [model]


def test_ollama_context_window_fits_the_prompt() -> None:
    from d3argus.providers.ollama import context_window

    small = REQUEST.model_copy(update={"max_output_tokens": 512})
    assert context_window(small) == 4096
    large = small.model_copy(update={"system": "x" * 70_000})
    assert context_window(large) >= 70_000 / 3.5 + 512
    huge = small.model_copy(update={"system": "x" * 900_000})
    assert context_window(huge) == 65536


def test_ollama_chat_streams_locally() -> None:
    request = REQUEST.model_copy(update={"model": "llama3.2:3b"})
    events = run(Ollama("http://127.0.0.1:11434", fake_ollama_transport()).stream(request))
    assert "".join(e.text for e in events if e.type == "text") == "Local answer."
    assert events[-1].type == "done"
    assert events[-1].output_tokens == 2
