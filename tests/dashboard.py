"""Test doubles for the dashboard: an in-memory keychain, a scripted chat model, a fake Ollama."""

import json
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import Any

import httpx2
import keyring
import keyring.backend
import pytest
from fastapi.testclient import TestClient

from d3argus.api.app import Settings, create_app
from d3argus.appdirs import resolve_app_dirs
from d3argus.providers.chat import ChatEvent, ChatRequest, ModelEntry, ProviderName
from d3argus.providers.keys import KeyStore
from d3argus.providers.ollama import Ollama

TOKEN = "test-token-" + "x" * 32
PORT = 48123
BASE = f"http://127.0.0.1:{PORT}"
AUTH = {"Authorization": f"Bearer {TOKEN}"}


class MemoryKeyring(keyring.backend.KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        super().__init__()  # type: ignore[no-untyped-call]
        self.values: dict[tuple[str, str], str] = {}

    def get_password(self, service: str, username: str) -> str | None:
        return self.values.get((service, username))

    def set_password(self, service: str, username: str, password: str) -> None:
        self.values[(service, username)] = password

    def delete_password(self, service: str, username: str) -> None:
        if (service, username) not in self.values:
            raise keyring.errors.PasswordDeleteError("not found")
        del self.values[(service, username)]


class ScriptedChat:
    """A chat model that records what it was sent and answers with fixed text."""

    def __init__(self, provider: ProviderName, reply: str = "See [F1].") -> None:
        self._provider = provider
        self.reply = reply
        self.requests: list[ChatRequest] = []

    @property
    def name(self) -> ProviderName:
        return self._provider

    @property
    def destination(self) -> str:
        return "test"

    async def models(self) -> list[ModelEntry]:
        return [ModelEntry(provider=self._provider, id="scripted-1", name="Scripted 1")]

    async def stream(self, request: ChatRequest) -> AsyncIterator[ChatEvent]:
        self.requests.append(request)
        for word in self.reply.split(" "):
            yield ChatEvent(type="text", text=word + " ")
        yield ChatEvent(type="done", model="scripted-1", input_tokens=10, output_tokens=3)


def fake_ollama_transport(models: list[str] | None = None) -> httpx2.MockTransport:
    installed = list(models or ["llama3.2:3b"])

    def handler(request: httpx2.Request) -> httpx2.Response:
        path = request.url.path
        if path == "/api/version":
            return httpx2.Response(200, json={"version": "0.9.0"})
        if path == "/api/tags":
            return httpx2.Response(
                200,
                json={
                    "models": [
                        {"name": m, "size": 2_000_000_000, "details": {"parameter_size": "3B"}}
                        for m in installed
                    ],
                },
            )
        if path == "/api/pull":
            name = json.loads(request.content)["model"]
            installed.append(name)
            lines = [
                {"status": "pulling manifest"},
                {"status": "downloading", "digest": "sha256:ab", "total": 100, "completed": 40},
                {"status": "downloading", "digest": "sha256:ab", "total": 100, "completed": 100},
                {"status": "success"},
            ]
            return httpx2.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())
        if path == "/api/delete":
            name = json.loads(request.content)["model"]
            if name in installed:
                installed.remove(name)
                return httpx2.Response(200)
            return httpx2.Response(404, json={"error": "model not found"})
        if path == "/api/chat":
            body = json.loads(request.content)
            lines = [
                {"message": {"role": "assistant", "content": "Local "}, "done": False},
                {"message": {"role": "assistant", "content": "answer."}, "done": False},
                {"done": True, "model": body["model"], "prompt_eval_count": 50, "eval_count": 2},
            ]
            return httpx2.Response(200, content="\n".join(json.dumps(x) for x in lines).encode())
        return httpx2.Response(404)

    return httpx2.MockTransport(handler)


@pytest.fixture
def memory_keyring() -> Iterator[MemoryKeyring]:
    previous = keyring.get_keyring()
    backend = MemoryKeyring()
    keyring.set_keyring(backend)
    try:
        yield backend
    finally:
        keyring.set_keyring(previous)


def make_client(
    *,
    chat: dict[str, ScriptedChat] | None = None,
    ollama_transport: httpx2.MockTransport | None = None,
    runner: Any = None,
    static_dir: Path | None = None,
) -> TestClient:
    transport = ollama_transport or fake_ollama_transport()
    settings = Settings(
        dirs=resolve_app_dirs(),
        token=TOKEN,
        port=PORT,
        static_dir=static_dir,
        keys=KeyStore(service="d3argus-test"),
        provider_factory=(lambda name: chat[name]) if chat else None,
        ollama_factory=lambda: Ollama(base_url="http://127.0.0.1:11434", transport=transport),
        runner=runner,
    )
    return TestClient(create_app(settings), base_url=BASE)


def sse(response: Any) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    name = "message"
    for line in response.iter_lines():
        if line.startswith("event: "):
            name = line[7:]
        elif line.startswith("data: "):
            events.append((name, json.loads(line[6:])))
    return events
