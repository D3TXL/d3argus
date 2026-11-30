"""OpenAI chat completions over the egress-guarded HTTP client (thin adapter, ADR-0006)."""

import json
from collections.abc import AsyncIterator
from typing import Any

import httpx2

from d3argus.providers.chat import ChatEvent, ChatRequest, ModelEntry, ProviderName
from d3argus.providers.egress import CLOUD_HOSTS, http_client

BASE_URL = "https://api.openai.com/v1"
_CHAT_PREFIXES = ("gpt-", "o1", "o3", "o4", "chatgpt-")
_NOT_CHAT = (
    "embedding",
    "whisper",
    "tts",
    "dall-e",
    "image",
    "audio",
    "realtime",
    "moderation",
    "transcribe",
    "search",
)


def _error_text(status: int, body: str) -> str:
    try:
        message = json.loads(body).get("error", {}).get("message", "")
    except (ValueError, AttributeError):
        message = ""
    if status == 401:
        return "OpenAI rejected the API key."
    if status == 404:
        return "OpenAI does not know that model."
    if status == 429:
        return "OpenAI is rate limiting this key or the account has no credit."
    return f"OpenAI returned an error ({status})" + (f": {message[:300]}" if message else ".")


class OpenAIChat:
    def __init__(self, api_key: str, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._client = http_client("openai", transport)
        self._headers = {"Authorization": f"Bearer {api_key}"}

    @property
    def name(self) -> ProviderName:
        return "openai"

    @property
    def destination(self) -> str:
        return CLOUD_HOSTS["openai"]

    async def aclose(self) -> None:
        await self._client.aclose()

    async def models(self) -> list[ModelEntry]:
        response = await self._client.get(f"{BASE_URL}/models", headers=self._headers)
        if response.status_code != 200:
            raise RuntimeError(_error_text(response.status_code, response.text))
        ids = sorted(
            {
                item["id"]
                for item in response.json().get("data", [])
                if isinstance(item, dict)
                and isinstance(item.get("id"), str)
                and item["id"].startswith(_CHAT_PREFIXES)
                and not any(word in item["id"] for word in _NOT_CHAT)
            },
            reverse=True,
        )
        return [ModelEntry(provider="openai", id=model_id, name=model_id) for model_id in ids]

    async def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        body: dict[str, Any] = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                *(m.model_dump() for m in request.messages),
            ],
            "max_completion_tokens": request.max_output_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        usage: dict[str, Any] = {}
        model = request.model
        finish = None
        try:
            async with self._client.stream(
                "POST", f"{BASE_URL}/chat/completions", headers=self._headers, json=body
            ) as response:
                if response.status_code != 200:
                    text = (await response.aread()).decode("utf-8", errors="replace")
                    yield ChatEvent(type="error", text=_error_text(response.status_code, text))
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    model = chunk.get("model", model)
                    usage = chunk.get("usage") or usage
                    for choice in chunk.get("choices", []):
                        delta = choice.get("delta", {}).get("content")
                        if delta:
                            yield ChatEvent(type="text", text=delta)
                        finish = choice.get("finish_reason") or finish
        except (httpx2.HTTPError, ValueError) as exc:
            yield ChatEvent(
                type="error", text=f"Could not reach api.openai.com ({type(exc).__name__})."
            )
            return
        yield ChatEvent(
            type="done",
            model=model,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            stop_reason=finish,
        )
