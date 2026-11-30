"""Local models through LM Studio (https://lmstudio.ai), reached only on a loopback address.

d3argus does not install LM Studio or download models for it. It lists the models LM Studio has on
disk (through LM Studio's own ``lms`` tool while the server is off), starts LM Studio's server bound
to a loopback address when the user asks, loads a model with a context window sized to the audit,
and chats through the OpenAI-compatible endpoint. Nothing sent to LM Studio leaves the machine.
"""

import asyncio
import json
import os
import re
import shutil
from collections.abc import AsyncIterator, Callable, Sequence
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx2

from d3argus.process import Captured, run_fixed
from d3argus.providers.chat import (
    ChatEvent,
    ChatRequest,
    ModelEntry,
    ProviderName,
    context_tokens,
)
from d3argus.providers.egress import http_client, loopback_url

DEFAULT_PORT = 1234
MODEL_KEY = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._\-/@:]{0,199}$")
"""How LM Studio names a model: ``publisher/model`` or a short name with size and format."""

Runner = Callable[[str, Sequence[str], float], Captured]


class LMStudioUnavailableError(Exception):
    pass


def find_cli() -> str | None:
    """LM Studio's command-line tool: on the PATH, or where LM Studio installs it."""
    found = shutil.which("lms")
    if found:
        return found
    candidate = Path.home() / ".lmstudio" / "bin" / ("lms.exe" if os.name == "nt" else "lms")
    return str(candidate) if candidate.is_file() and os.access(candidate, os.X_OK) else None


def valid_model_key(key: str) -> bool:
    return MODEL_KEY.match(key) is not None


def _default_runner(executable: str, args: Sequence[str], timeout: float) -> Captured:
    return run_fixed(executable, args, timeout=timeout, extra_env={"HOME": str(Path.home())})


def _error_message(text: str) -> str:
    try:
        error = json.loads(text).get("error")
    except (ValueError, AttributeError):
        return ""
    if isinstance(error, dict):
        error = error.get("message")
    return str(error)[:300] if error else ""


def _details(*parts: object) -> str | None:
    label = " · ".join(str(part) for part in parts if part)
    return label or None


def _entry(item: dict[str, Any], *, from_cli: bool) -> ModelEntry | None:
    """One downloaded language model, from the server's catalog or from ``lms ls --json``."""
    key = item.get("modelKey" if from_cli else "key")
    if item.get("type") != "llm" or not isinstance(key, str) or not valid_model_key(key):
        return None
    name = item.get("displayName" if from_cli else "display_name")
    size = item.get("sizeBytes" if from_cli else "size_bytes")
    quantization = item.get("quantization") or {}
    return ModelEntry(
        provider="lmstudio",
        id=key,
        name=name[:200] if isinstance(name, str) and name else key,
        size_bytes=size if isinstance(size, int) else None,
        details=_details(
            item.get("paramsString" if from_cli else "params_string"),
            quantization.get("name") if isinstance(quantization, dict) else None,
        ),
        loaded=None if from_cli else bool(item.get("loaded_instances")),
    )


class LMStudio:
    def __init__(
        self,
        base_url: str | None = None,
        transport: httpx2.AsyncBaseTransport | None = None,
        *,
        cli: str | None = None,
        runner: Runner | None = None,
        find: Callable[[], str | None] = find_cli,
    ) -> None:
        self.base_url = base_url or loopback_url(
            os.environ.get("D3ARGUS_LMSTUDIO_URL"), DEFAULT_PORT
        )
        self._client = http_client("lmstudio", transport)
        self._cli = cli if cli is not None else find()
        self._run = runner or _default_runner

    @property
    def name(self) -> ProviderName:
        return "lmstudio"

    @property
    def destination(self) -> str:
        return "this computer (LM Studio)"

    @property
    def installed(self) -> bool:
        return self._cli is not None

    async def aclose(self) -> None:
        await self._client.aclose()

    async def _catalog(self) -> list[dict[str, Any]] | None:
        """Every model LM Studio knows, with its loaded instances; ``None`` if the server is off."""
        try:
            response = await self._client.get(f"{self.base_url}/api/v1/models", timeout=5.0)
            models = response.json().get("models") if response.status_code == 200 else None
        except (httpx2.HTTPError, ValueError, AttributeError):
            return None
        return [m for m in models if isinstance(m, dict)] if isinstance(models, list) else None

    async def running(self) -> bool:
        return await self._catalog() is not None

    async def _cli_models(self) -> list[ModelEntry] | None:
        if self._cli is None:
            return None
        captured = await asyncio.to_thread(self._run, self._cli, ["ls", "--json", "--llm"], 20.0)
        if captured.returncode != 0:
            return None
        try:
            items = json.loads(captured.stdout)
        except ValueError:
            return None
        if not isinstance(items, list):
            return None
        entries = (_entry(i, from_cli=True) for i in items if isinstance(i, dict))
        return [e for e in entries if e is not None]

    async def models(self) -> list[ModelEntry]:
        catalog = await self._catalog()
        if catalog is not None:
            entries = [e for e in (_entry(i, from_cli=False) for i in catalog) if e is not None]
        else:
            listed = await self._cli_models()
            if listed is None:
                raise LMStudioUnavailableError(
                    "LM Studio's server is not running."
                    if self.installed
                    else "LM Studio is not installed."
                )
            entries = listed
        return sorted(entries, key=lambda m: m.name.lower())

    async def start_server(self) -> bool:
        """Start LM Studio's server on the configured loopback address (never with CORS, never on
        the network), and wait until it answers."""
        if self._cli is None:
            return False
        parts = urlsplit(self.base_url)
        host = parts.hostname or "127.0.0.1"
        bind = "127.0.0.1" if host == "localhost" else host
        args = ["server", "start", "--bind", bind, "--port", str(parts.port or DEFAULT_PORT)]
        captured = await asyncio.to_thread(self._run, self._cli, args, 60.0)
        if captured.returncode != 0:
            return False
        for _ in range(40):
            if await self.running():
                return True
            await asyncio.sleep(0.25)
        return False

    async def unload(self, key: str) -> bool:
        catalog = await self._catalog()
        if catalog is None:
            raise LMStudioUnavailableError("LM Studio's server is not running.")
        model = next((m for m in catalog if m.get("key") == key), None)
        if model is None:
            return False
        for instance in model.get("loaded_instances") or []:
            if isinstance(instance, dict) and isinstance(instance.get("id"), str):
                await self._client.post(
                    f"{self.base_url}/api/v1/models/unload",
                    json={"instance_id": instance["id"]},
                    timeout=60.0,
                )
        return True

    async def _load(self, key: str, context: int) -> tuple[str | None, str]:
        """Load ``key`` with ``context`` tokens. Returns the instance id, or an error message."""
        try:
            response = await self._client.post(
                f"{self.base_url}/api/v1/models/load",
                json={"model": key, "context_length": context},
                timeout=httpx2.Timeout(None, connect=10.0),
            )
        except httpx2.HTTPError:
            return None, "LM Studio stopped answering while loading the model."
        if response.status_code != 200:
            message = _error_message(response.text)
            return None, f"LM Studio could not load the model: {message}" if message else (
                f"LM Studio could not load the model ({response.status_code})."
            )
        instance = response.json().get("instance_id")
        return (instance, "") if isinstance(instance, str) else (None, "Unexpected answer.")

    async def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        catalog = await self._catalog()
        if catalog is None:
            yield ChatEvent(
                type="error", text="LM Studio's server is not running. Start it from Models."
            )
            return
        model = next(
            (m for m in catalog if m.get("key") == request.model and m.get("type") == "llm"), None
        )
        if model is None:
            # LM Studio answers with whichever model is loaded when the name is unknown. The user
            # picked a specific model, so an unknown name is an error, not a substitution.
            yield ChatEvent(type="error", text=f"LM Studio has no model called {request.model}.")
            return
        limit = model.get("max_context_length")
        ceiling = min(65536, limit) if isinstance(limit, int) and limit > 0 else 65536
        needed = context_tokens(request, ceiling=ceiling)
        instances = [i for i in model.get("loaded_instances") or [] if isinstance(i, dict)]
        usable = [
            i
            for i in instances
            if isinstance(i.get("id"), str)
            and int((i.get("config") or {}).get("context_length") or 0) >= needed
        ]
        if usable:
            instance: str | None = usable[0]["id"]
        else:
            display = model.get("display_name") or request.model
            verb = "Reloading" if instances else "Loading"
            yield ChatEvent(
                type="status",
                text=f"{verb} {display} with room for {needed:,} tokens…",
            )
            if instances:
                await self.unload(request.model)
            instance, problem = await self._load(request.model, needed)
            if instance is None:
                yield ChatEvent(type="error", text=problem)
                return
        body: dict[str, Any] = {
            "model": instance,
            "messages": [
                {"role": "system", "content": request.system},
                *(m.model_dump() for m in request.messages),
            ],
            "max_tokens": request.max_output_tokens,
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        usage: dict[str, Any] = {}
        answered_by = request.model
        finish = None
        try:
            async with self._client.stream(
                "POST", f"{self.base_url}/v1/chat/completions", json=body, timeout=None
            ) as response:
                if response.status_code != 200:
                    message = _error_message((await response.aread()).decode("utf-8", "replace"))
                    yield ChatEvent(
                        type="error",
                        text=f"LM Studio could not run the model: {message}"
                        if message
                        else f"LM Studio returned an error ({response.status_code}).",
                    )
                    return
                async for line in response.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:].strip()
                    if data == "[DONE]":
                        break
                    chunk = json.loads(data)
                    if "error" in chunk:
                        yield ChatEvent(type="error", text=_error_message(data) or "Model error.")
                        return
                    answered_by = chunk.get("model", answered_by)
                    usage = chunk.get("usage") or usage
                    for choice in chunk.get("choices", []):
                        delta = (choice.get("delta") or {}).get("content")
                        if delta:
                            yield ChatEvent(type="text", text=delta)
                        finish = choice.get("finish_reason") or finish
        except (httpx2.HTTPError, ValueError):
            yield ChatEvent(type="error", text="LM Studio stopped answering.")
            return
        yield ChatEvent(
            type="done",
            model=answered_by,
            input_tokens=usage.get("prompt_tokens"),
            output_tokens=usage.get("completion_tokens"),
            stop_reason=finish,
        )
