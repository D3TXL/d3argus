"""Types shared by the streaming chat adapters (Anthropic, OpenAI, Ollama, LM Studio)."""

from collections.abc import AsyncIterator
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

ProviderName = Literal["anthropic", "openai", "ollama", "lmstudio"]
LOCAL_PROVIDERS: frozenset[str] = frozenset({"ollama", "lmstudio"})
"""Providers that run on this computer and are reached on a loopback address only."""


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
    type: Literal["status", "text", "done", "error", "refusal"]
    """``status`` is progress shown to the user (loading a model); the last event is ``done``,
    ``error`` or ``refusal``."""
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
    loaded: bool | None = None
    """For local runtimes that keep models in memory: whether it is loaded now."""


def context_tokens(request: ChatRequest, ceiling: int = 65536) -> int:
    """Context window to ask a local runtime for: the prompt (about 3.5 characters per token)
    plus the answer, rounded up to a power of two. Local runtimes default to a few thousand
    tokens and silently drop the start of the prompt beyond it, which is where the audit is."""
    characters = len(request.system) + sum(len(m.content) for m in request.messages)
    needed = int(characters / 3.5) + request.max_output_tokens + 512
    return max(4096, min(ceiling, 1 << (needed - 1).bit_length()))


class ChatProvider(Protocol):
    @property
    def name(self) -> ProviderName: ...

    @property
    def destination(self) -> str:
        """Host the requests go to, as shown in the transfer preview."""
        ...

    async def models(self) -> list[ModelEntry]: ...

    def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]: ...
