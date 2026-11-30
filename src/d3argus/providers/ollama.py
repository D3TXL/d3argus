"""Local models through Ollama (https://ollama.com), reached only on a loopback address.

d3argus does not install or start Ollama. When it is running, models can be listed, downloaded
with progress, removed, and used for chat. Nothing sent to Ollama leaves the machine.
"""

import json
import os
import re
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Any

import httpx2

from d3argus.providers.chat import ChatEvent, ChatRequest, ModelEntry, ProviderName
from d3argus.providers.egress import http_client, ollama_base_url

MODEL_NAME = re.compile(
    r"^[A-Za-z0-9][A-Za-z0-9._\-]*(?:/[A-Za-z0-9._\-]+)*(?::[A-Za-z0-9._\-]+)?$"
)
"""Ollama model references: ``llama3.2``, ``qwen2.5-coder:7b``, ``hf.co/org/repo:Q4_K_M``."""


@dataclass(frozen=True)
class PullProgress:
    status: str
    completed: int | None = None
    total: int | None = None
    error: str | None = None
    done: bool = False


class OllamaUnavailableError(Exception):
    pass


def context_window(request: ChatRequest) -> int:
    """Tokens to ask Ollama for: the prompt (about 3.5 characters per token) plus the answer."""
    characters = len(request.system) + sum(len(m.content) for m in request.messages)
    needed = int(characters / 3.5) + request.max_output_tokens + 512
    return max(4096, min(65536, 1 << (needed - 1).bit_length()))


def valid_model_name(name: str) -> bool:
    return len(name) <= 200 and MODEL_NAME.match(name) is not None


class Ollama:
    def __init__(
        self, base_url: str | None = None, transport: httpx2.AsyncBaseTransport | None = None
    ) -> None:
        self.base_url = base_url or ollama_base_url(os.environ.get("OLLAMA_HOST"))
        self._client = http_client("ollama", transport)

    @property
    def name(self) -> ProviderName:
        return "ollama"

    @property
    def destination(self) -> str:
        return "this computer (Ollama)"

    async def aclose(self) -> None:
        await self._client.aclose()

    async def version(self) -> str | None:
        try:
            response = await self._client.get(f"{self.base_url}/api/version", timeout=3.0)
        except httpx2.HTTPError:
            return None
        if response.status_code != 200:
            return None
        version = response.json().get("version")
        return version if isinstance(version, str) else "unknown"

    async def models(self) -> list[ModelEntry]:
        try:
            response = await self._client.get(f"{self.base_url}/api/tags", timeout=5.0)
        except httpx2.HTTPError as exc:
            raise OllamaUnavailableError("Ollama is not running") from exc
        entries = []
        for item in response.json().get("models", []):
            if not isinstance(item, dict) or not isinstance(item.get("name"), str):
                continue
            details = item.get("details") or {}
            label = " · ".join(
                str(details[key])
                for key in ("parameter_size", "quantization_level")
                if details.get(key)
            )
            entries.append(
                ModelEntry(
                    provider="ollama",
                    id=item["name"],
                    name=item["name"],
                    size_bytes=item.get("size") if isinstance(item.get("size"), int) else None,
                    details=label or None,
                ),
            )
        return sorted(entries, key=lambda m: m.id)

    async def pull(self, model: str) -> AsyncIterator[PullProgress]:
        if not valid_model_name(model):
            yield PullProgress(status="error", error="invalid model name", done=True)
            return
        body = {"model": model, "name": model, "stream": True}
        try:
            async with self._client.stream(
                "POST", f"{self.base_url}/api/pull", json=body, timeout=None
            ) as response:
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    data: dict[str, Any] = json.loads(line)
                    if "error" in data:
                        yield PullProgress(
                            status="error", error=str(data["error"])[:300], done=True
                        )
                        return
                    status = str(data.get("status", ""))[:200]
                    yield PullProgress(
                        status=status,
                        completed=data.get("completed"),
                        total=data.get("total"),
                        done=status == "success",
                    )
        except httpx2.HTTPError:
            yield PullProgress(status="error", error="Ollama is not running", done=True)

    async def delete(self, model: str) -> bool:
        if not valid_model_name(model):
            return False
        try:
            response = await self._client.request(
                "DELETE", f"{self.base_url}/api/delete", json={"model": model, "name": model}
            )
        except httpx2.HTTPError as exc:
            raise OllamaUnavailableError("Ollama is not running") from exc
        return response.status_code == 200

    async def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        body = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                *(m.model_dump() for m in request.messages),
            ],
            "stream": True,
            "options": {
                "num_predict": request.max_output_tokens,
                # Ollama's default context is a few thousand tokens and silently drops the start
                # of the prompt beyond it, which is where the audit is. Size it to the request.
                "num_ctx": context_window(request),
            },
        }
        try:
            async with self._client.stream(
                "POST", f"{self.base_url}/api/chat", json=body, timeout=None
            ) as response:
                if response.status_code != 200:
                    text = (await response.aread()).decode("utf-8", errors="replace")
                    try:
                        message = json.loads(text).get("error", "")
                    except ValueError:
                        message = ""
                    yield ChatEvent(
                        type="error",
                        text=f"Ollama could not run the model: {str(message)[:300]}"
                        if message
                        else f"Ollama returned an error ({response.status_code}).",
                    )
                    return
                async for line in response.aiter_lines():
                    if not line.strip():
                        continue
                    data = json.loads(line)
                    if "error" in data:
                        yield ChatEvent(type="error", text=str(data["error"])[:300])
                        return
                    content = (data.get("message") or {}).get("content")
                    if content:
                        yield ChatEvent(type="text", text=content)
                    if data.get("done"):
                        yield ChatEvent(
                            type="done",
                            model=data.get("model", request.model),
                            input_tokens=data.get("prompt_eval_count"),
                            output_tokens=data.get("eval_count"),
                            stop_reason=data.get("done_reason"),
                        )
                        return
        except (httpx2.HTTPError, ValueError):
            yield ChatEvent(type="error", text="Ollama is not running on this computer.")
