"""Request and response types shared by every provider adapter."""

import hashlib
import json
from enum import StrEnum
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Message(_Model):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1)


class CompletionRequest(_Model):
    model: str = Field(min_length=1, max_length=200)
    """Provider-specific model id, taken from user configuration. Never hardcoded in the engine."""
    system: str
    messages: tuple[Message, ...] = Field(min_length=1)
    output_schema: dict[str, Any] | None = None
    """JSON Schema for structured output. When set, the response must carry parsed ``data``."""
    max_output_tokens: int = Field(ge=1, le=200_000)
    timeout_s: float = Field(gt=0, le=600)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)

    def fingerprint(self) -> str:
        """Stable hash of the request, used for caching and idempotent retries."""
        canonical = json.dumps(
            self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class Usage(_Model):
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)


class StopReason(StrEnum):
    END = "end"
    MAX_TOKENS = "max_tokens"
    OTHER = "other"


class CompletionResponse(_Model):
    provider: str
    model: str
    """The model the provider reports having used, which may differ from the requested alias."""
    text: str
    data: dict[str, Any] | None = None
    usage: Usage
    stop_reason: StopReason
    request_id: str | None = None
    latency_ms: int = Field(ge=0)


@runtime_checkable
class Provider(Protocol):
    """A language model provider.

    Contract (enforced by tests/contract):

    * Returns a :class:`CompletionResponse` or raises a
      :class:`~d3argus.providers.errors.ProviderError`. No other exception type may escape.
    * When ``request.output_schema`` is set, ``response.data`` is a dict; otherwise the call fails
      with ``InvalidResponseError``.
    * Refusals raise ``RefusalError`` and are never retried with a rephrased prompt.
    * Usage is reported as the provider returned it.
    """

    @property
    def name(self) -> str: ...

    async def complete(self, request: CompletionRequest) -> CompletionResponse: ...
