"""Claude through Anthropic's official Python SDK, on the egress-guarded HTTP client."""

from collections.abc import AsyncIterator
from typing import Any

import anthropic
import httpx2

from d3argus.providers.chat import ChatEvent, ChatRequest, ModelEntry, ProviderName
from d3argus.providers.egress import CLOUD_HOSTS, http_client

DEFAULT_MODEL = "claude-opus-5-5"
BASE_URL = "https://api.anthropic.com"
_FALLBACK_BETA = "server-side-fallback-2026-07-01"
_FALLBACK_MODELS = {
    "claude-fable-5-2",
    "claude-fable-5-1",
    "claude-opus-5-5",
    "claude-opus-5",
    "claude-sonnet-5-5",
}
"""Models that accept server-side refusal fallbacks. Security questions can trip safety
classifiers; with a fallback the API answers on another model instead of stopping."""


def _error_text(exc: Exception) -> str:
    if isinstance(exc, anthropic.AuthenticationError):
        return "Anthropic rejected the API key."
    if isinstance(exc, anthropic.PermissionDeniedError):
        return "This API key is not allowed to use that model."
    if isinstance(exc, anthropic.NotFoundError):
        return "Anthropic does not know that model."
    if isinstance(exc, anthropic.RateLimitError):
        return "Anthropic is rate limiting this key. Try again in a moment."
    if isinstance(exc, anthropic.BadRequestError):
        return f"Anthropic rejected the request: {exc.message[:300]}"
    if isinstance(exc, anthropic.APIStatusError):
        return f"Anthropic returned an error ({exc.status_code})."
    if isinstance(exc, anthropic.APIConnectionError):
        return "Could not reach api.anthropic.com."
    return f"Request failed: {type(exc).__name__}"


class AnthropicChat:
    def __init__(self, api_key: str, transport: httpx2.AsyncBaseTransport | None = None) -> None:
        self._client = anthropic.AsyncAnthropic(
            api_key=api_key,
            base_url=BASE_URL,  # explicit, so ANTHROPIC_BASE_URL cannot redirect traffic
            http_client=http_client("anthropic", transport),
            max_retries=2,
        )

    @property
    def name(self) -> ProviderName:
        return "anthropic"

    @property
    def destination(self) -> str:
        return CLOUD_HOSTS["anthropic"]

    async def aclose(self) -> None:
        await self._client.close()

    async def models(self) -> list[ModelEntry]:
        entries = [
            ModelEntry(provider="anthropic", id=info.id, name=info.display_name)
            async for info in self._client.models.list(limit=100)
        ]
        # The default model first, then the API's order (newest first).
        entries.sort(key=lambda m: m.id != DEFAULT_MODEL)
        return entries

    async def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        params: dict[str, Any] = {
            "model": request.model,
            "max_tokens": request.max_output_tokens,
            "system": request.system,
            "messages": [m.model_dump() for m in request.messages],
        }
        try:
            if request.model in _FALLBACK_MODELS:
                manager: Any = self._client.beta.messages.stream(
                    **params, betas=[_FALLBACK_BETA], fallbacks="default"
                )
            else:
                manager = self._client.messages.stream(**params)
            async with manager as stream:
                async for text in stream.text_stream:
                    yield ChatEvent(type="text", text=text)
                final = await stream.get_final_message()
        except Exception as exc:  # noqa: BLE001 - every failure becomes an error event
            yield ChatEvent(type="error", text=_error_text(exc))
            return
        usage = final.usage
        if final.stop_reason == "refusal":
            details = getattr(final, "stop_details", None)
            category = getattr(details, "category", None)
            yield ChatEvent(
                type="refusal",
                text="The model declined to answer"
                + (f" ({category})." if category else ".")
                + " Try rephrasing the question around the fix rather than the attack.",
                model=final.model,
                input_tokens=usage.input_tokens,
                output_tokens=usage.output_tokens,
                stop_reason="refusal",
            )
            return
        yield ChatEvent(
            type="done",
            model=final.model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            stop_reason=final.stop_reason,
        )
