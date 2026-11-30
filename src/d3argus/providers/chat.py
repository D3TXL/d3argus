"""Types shared by the streaming chat adapters (Anthropic, OpenAI, Ollama)."""

from collections.abc import AsyncIterator
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

ProviderName = Literal["anthropic", "openai", "ollama"]


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ChatMessage(_Model):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=20_000)


class ChatRequest(_Model):
    model: str = Field(min_length=1, max_length=200)
    system: str
    messages: tuple[ChatMessage, ...] = Field(min_length=1, max_length=100)
    max_output_tokens: int = Field(default=8_000, ge=1, le=64_000)


class ChatEvent(_Model):
    type: Literal["text", "done", "error", "refusal"]
    text: str = ""
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    stop_reason: str | None = None


class ModelEntry(_Model):
    provider: ProviderName
    id: str
    name: str
    size_bytes: int | None = None
    details: str | None = None


class ChatProvider(Protocol):
    @property
    def name(self) -> ProviderName: ...

    @property
    def destination(self) -> str:
        """Host the requests go to, as shown in the transfer preview."""
        ...

    async def models(self) -> list[ModelEntry]: ...

    def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]: ...
