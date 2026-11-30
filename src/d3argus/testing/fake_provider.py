"""A deterministic, scripted provider for tests and CI runs without API keys."""

import json
from collections import deque
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Any

from d3argus.providers.base import CompletionRequest, CompletionResponse, StopReason, Usage
from d3argus.providers.errors import InvalidResponseError, ProviderError


@dataclass(frozen=True)
class FakeReply:
    data: dict[str, Any] | None = None
    text: str | None = None
    stop_reason: StopReason = StopReason.END
    model: str | None = None


def estimate_tokens(text: str) -> int:
    """Rough, deterministic token estimate (about four characters per token)."""
    return max(1, len(text) // 4) if text else 0


class FakeProvider:
    """Replays scripted replies or errors in order and records every request."""

    def __init__(self, script: Iterable[FakeReply | ProviderError] = (), *, name: str = "fake"):
        self._name = name
        self._script: deque[FakeReply | ProviderError] = deque(script)
        self.requests: list[CompletionRequest] = []

    @property
    def name(self) -> str:
        return self._name

    async def complete(self, request: CompletionRequest) -> CompletionResponse:
        self.requests.append(request)
        if not self._script:
            raise InvalidResponseError(self._name, "no scripted reply left")
        item = self._script.popleft()
        if isinstance(item, ProviderError):
            raise item
        if request.output_schema is not None and item.data is None:
            raise InvalidResponseError(self._name, "structured output requested but not returned")
        text = item.text if item.text is not None else json.dumps(item.data, sort_keys=True)
        prompt = request.system + "".join(m.content for m in request.messages)
        return CompletionResponse(
            provider=self._name,
            model=item.model or request.model,
            text=text,
            data=item.data,
            usage=Usage(input_tokens=estimate_tokens(prompt), output_tokens=estimate_tokens(text)),
            stop_reason=item.stop_reason,
            request_id=f"fake-{len(self.requests)}",
            latency_ms=0,
        )
