"""The single point where data leaves the machine (ADR-0006).

Every request to a model provider is built here: text is scrubbed of anything that looks like a
credential, the destination is checked against a fixed allowlist on every HTTP request, and each
transfer is written to a local ledger (size, hash and outcome, never content). Local providers
(Ollama and LM Studio on a loopback address) go through the same client but never leave the
machine.
"""

import hashlib
import ipaddress
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlsplit

import httpx2

from d3argus.providers.chat import LOCAL_PROVIDERS, ChatMessage, ChatRequest, ProviderName
from d3argus.redaction.patterns import Scrubber
from d3argus.storage.db import Storage, TransferRecord

CLOUD_HOSTS: dict[str, str] = {
    "anthropic": "api.anthropic.com",
    "openai": "api.openai.com",
}
TIMEOUT = httpx2.Timeout(120.0, connect=10.0)


class EgressBlockedError(Exception):
    """A request tried to reach a destination outside the allowlist."""


def is_loopback(host: str) -> bool:
    host = host.strip("[]")
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def _guard(
    allowed: str | None, transport: "httpx2.AsyncBaseTransport | None" = None
) -> "httpx2.AsyncClient":
    async def check(request: httpx2.Request) -> None:
        host = request.url.host
        permitted = (request.url.scheme == "https" and allowed is not None and host == allowed) or (
            allowed is None and request.url.scheme == "http" and is_loopback(host)
        )
        if not permitted:
            raise EgressBlockedError(f"blocked request to {host}")
        # SDKs add headers describing this machine (OS, CPU, Python version). Not needed, not sent.
        for name in [n for n in request.headers if n.lower().startswith("x-stainless-")]:
            del request.headers[name]

    return httpx2.AsyncClient(
        transport=transport,
        timeout=TIMEOUT,
        follow_redirects=False,
        trust_env=False,  # proxies and certificates from the environment are not trusted
        event_hooks={"request": [check]},
    )


def http_client(
    provider: ProviderName, transport: "httpx2.AsyncBaseTransport | None" = None
) -> "httpx2.AsyncClient":
    """An HTTP client that can only reach the given provider's host (loopback for local ones).

    ``transport`` exists for tests; the destination check runs before any transport sees the
    request."""
    return _guard(None if provider in LOCAL_PROVIDERS else CLOUD_HOSTS[provider], transport)


@dataclass(frozen=True)
class PreparedChat:
    provider: ProviderName
    destination: str
    request: ChatRequest
    bytes: int
    redactions: int
    redaction_kinds: tuple[str, ...]
    context_sha256: str
    """Hash of the scrubbed system prompt; the user acknowledges this exact content."""

    @property
    def leaves_machine(self) -> bool:
        return self.provider not in LOCAL_PROVIDERS


class Egress:
    def __init__(self, database: Path, scrubber: Scrubber | None = None) -> None:
        self._database = database
        self._scrubber = scrubber or Scrubber()

    def prepare(
        self, provider: ProviderName, destination: str, request: ChatRequest
    ) -> PreparedChat:
        system = self._scrubber.scrub(request.system)
        count = system.redactions
        kinds = set(system.kinds)
        messages = []
        for message in request.messages:
            scrubbed = self._scrubber.scrub(message.content)
            count += scrubbed.redactions
            kinds.update(scrubbed.kinds)
            messages.append(ChatMessage(role=message.role, content=scrubbed.text))
        clean = request.model_copy(update={"system": system.text, "messages": tuple(messages)})
        body = json.dumps(clean.model_dump(mode="json"), ensure_ascii=False).encode("utf-8")
        return PreparedChat(
            provider=provider,
            destination=destination,
            request=clean,
            bytes=len(body),
            redactions=count,
            redaction_kinds=tuple(sorted(kinds)),
            context_sha256=hashlib.sha256(system.text.encode("utf-8")).hexdigest(),
        )

    def record(
        self,
        prepared: PreparedChat,
        *,
        purpose: str,
        scan_id: str | None,
        outcome: str,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        body = json.dumps(prepared.request.model_dump(mode="json"), ensure_ascii=False)
        storage = Storage.open(self._database)
        try:
            storage.record_transfer(
                TransferRecord(
                    at=datetime.now(UTC),
                    provider=prepared.provider,
                    model=prepared.request.model,
                    destination=prepared.destination,
                    purpose=purpose,
                    scan_id=scan_id,
                    bytes_sent=prepared.bytes,
                    redactions=prepared.redactions,
                    sha256=hashlib.sha256(body.encode("utf-8")).hexdigest(),
                    input_tokens=input_tokens,
                    output_tokens=output_tokens,
                    outcome=outcome,
                ),
            )
        finally:
            storage.close()


def loopback_url(env_value: str | None, default_port: int) -> str:
    """A local runtime's address. Only loopback addresses are accepted: d3argus never reaches a
    LAN host, whatever the environment says."""
    default = f"http://127.0.0.1:{default_port}"
    if not env_value:
        return default
    value = env_value if "://" in env_value else f"http://{env_value}"
    try:
        parts = urlsplit(value)
        port = parts.port or default_port
    except ValueError:
        return default
    host = parts.hostname or ""
    if parts.scheme != "http" or not is_loopback(host):
        return default
    host = f"[{host}]" if ":" in host else host
    return f"http://{host}:{port}"


def ollama_base_url(env_value: str | None) -> str:
    """Ollama's address, from ``OLLAMA_HOST`` when that is a loopback address."""
    return loopback_url(env_value, 11434)
