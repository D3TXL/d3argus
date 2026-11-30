"""Test doubles for the dashboard: an in-memory keychain, a scripted chat model, fake Ollama and
LM Studio servers, and a fake ``lms`` tool."""

import json
from collections.abc import AsyncIterator, Iterator, Sequence
from pathlib import Path
from typing import Any

import httpx2
import keyring
import keyring.backend
import pytest
from fastapi.testclient import TestClient

from d3argus.api.app import Settings, create_app
from d3argus.appdirs import resolve_app_dirs
from d3argus.process import Captured
from d3argus.providers.chat import ChatEvent, ChatRequest, ModelEntry, ProviderName
from d3argus.providers.keys import KeyStore
from d3argus.providers.lmstudio import LMStudio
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


QWEN_ID = "qwen3-30b-a3b-instruct-2507-mlx"
"""An LM Studio model identifier (LM Studio calls the field ``key``; it is not a secret)."""

STUDIO_MODELS = [
    {
        "type": "llm",
        "key": QWEN_ID,
        "display_name": "Qwen3 30B A3B Instruct 2507",
        "size_bytes": 17_190_788_021,
        "params_string": "30B",
        "quantization": {"name": "4bit", "bits_per_weight": 4},
        "max_context_length": 262144,
    },
    {
        "type": "embedding",
        "key": "text-embedding-nomic-embed-text-v1.5",
        "display_name": "Nomic Embed Text v1.5",
        "max_context_length": 2048,
    },
]


class FakeStudio:
    """LM Studio's REST API and OpenAI-compatible chat, with models that load and unload."""

    def __init__(self, loaded: dict[str, int] | None = None, *, running: bool = True) -> None:
        self.loaded = dict(loaded or {})  # model key -> context length
        self.requests: list[httpx2.Request] = []
        self.up = [running]

    def catalog(self) -> list[dict[str, Any]]:
        return [
            {
                **m,
                "loaded_instances": [
                    {"id": m["key"], "config": {"context_length": self.loaded[m["key"]]}}
                ]
                if m["key"] in self.loaded
                else [],
            }
            for m in STUDIO_MODELS
        ]

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        if not self.up[0]:
            raise httpx2.ConnectError("connection refused", request=request)
        self.requests.append(request)
        path = request.url.path
        if path == "/api/v1/models":
            return httpx2.Response(200, json={"models": self.catalog()})
        if path == "/api/v1/models/load":
            body = json.loads(request.content)
            self.loaded[body["model"]] = body["context_length"]
            return httpx2.Response(200, json={"instance_id": body["model"], "status": "loaded"})
        if path == "/api/v1/models/unload":
            self.loaded.pop(json.loads(request.content)["instance_id"], None)
            return httpx2.Response(200, json={"instance_id": "x"})
        if path == "/v1/chat/completions":
            model = json.loads(request.content)["model"]
            chunks = [
                {"model": model, "choices": [{"delta": {"content": "Local "}}]},
                {"model": model, "choices": [{"delta": {"content": "Qwen."}}]},
                {"model": model, "choices": [{"delta": {}, "finish_reason": "stop"}]},
                {
                    "model": model,
                    "choices": [],
                    "usage": {"prompt_tokens": 80, "completion_tokens": 2},
                },
            ]
            body = "".join(f"data: {json.dumps(c)}\n\n" for c in chunks) + "data: [DONE]\n\n"
            return httpx2.Response(200, content=body.encode())
        return httpx2.Response(404)

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self.handler)


class FakeLms:
    """LM Studio's ``lms`` command: records each call, lists models, starts the server."""

    def __init__(self, studio_up: list[bool] | None = None) -> None:
        self.calls: list[list[str]] = []
        self.studio_up = studio_up

    def __call__(self, executable: str, args: Sequence[str], timeout: float) -> Captured:
        self.calls.append([executable, *args])
        if list(args[:1]) == ["ls"]:
            listed = [
                {
                    "type": m["type"],
                    "modelKey": m["key"],
                    "displayName": m["display_name"],
                    "sizeBytes": m.get("size_bytes"),
                    "paramsString": m.get("params_string"),
                    "quantization": m.get("quantization"),
                }
                for m in STUDIO_MODELS
            ]
            return Captured(0, json.dumps(listed), "")
        if list(args[:2]) == ["server", "start"]:
            if self.studio_up is not None:
                self.studio_up[0] = True
            return Captured(0, "Success! Server is now running on port 1234", "")
        return Captured(1, "", "unknown command")


def studio_off() -> httpx2.MockTransport:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("connection refused", request=request)

    return httpx2.MockTransport(refuse)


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
    studio: FakeStudio | None = None,
    lms: FakeLms | None = None,
    runner: Any = None,
    static_dir: Path | None = None,
) -> TestClient:
    transport = ollama_transport or fake_ollama_transport()
    studio_transport = (studio or FakeStudio()).transport()
    settings = Settings(
        dirs=resolve_app_dirs(),
        token=TOKEN,
        port=PORT,
        static_dir=static_dir,
        keys=KeyStore(service="d3argus-test"),
        provider_factory=(lambda name: chat[name]) if chat else None,
        ollama_factory=lambda: Ollama(base_url="http://127.0.0.1:11434", transport=transport),
        lmstudio_factory=lambda: LMStudio(
            "http://127.0.0.1:1234", studio_transport, cli="/opt/lms", runner=lms or FakeLms()
        ),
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
