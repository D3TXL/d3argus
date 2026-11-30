"""The dashboard's boundary: only its own page, with its own token, can use the local API."""

import asyncio
import importlib
import pkgutil
import re
from pathlib import Path

import httpx2
import pytest

import d3argus
from d3argus.providers.egress import EgressBlockedError, http_client, ollama_base_url
from d3argus.redaction.patterns import Scrubber
from tests.dashboard import AUTH, BASE, TOKEN, MemoryKeyring, make_client
from tests.helpers import write

pytestmark = pytest.mark.usefixtures("memory_keyring")


def test_api_requires_the_session_token() -> None:
    client = make_client()
    assert client.get("/api/session").status_code == 401
    assert client.get("/api/session", headers={"Authorization": "Bearer wrong"}).status_code == 401
    assert client.get("/api/session", headers={"Authorization": TOKEN}).status_code == 401
    assert client.get("/api/session", headers=AUTH).status_code == 200


@pytest.mark.parametrize(
    "host",
    ["evil.example:48123", "127.0.0.1", "127.0.0.1:1", "localhost.evil.example:48123", ""],
)
def test_dns_rebinding_is_refused_even_with_the_token(host: str) -> None:
    client = make_client()
    response = client.get("/api/session", headers={**AUTH, "Host": host})
    assert response.status_code == 403
    response = client.get("/", headers={"Host": host})
    assert response.status_code == 403


@pytest.mark.parametrize(
    "headers",
    [
        {"Origin": "https://evil.example"},
        {"Origin": "http://127.0.0.1:1"},
        {"Origin": "null"},
        {"Sec-Fetch-Site": "cross-site"},
    ],
)
def test_cross_site_requests_are_refused(headers: dict[str, str]) -> None:
    client = make_client()
    response = client.post("/api/keys/anthropic", headers={**AUTH, **headers}, json={})
    assert response.status_code == 403


def test_same_origin_requests_are_allowed() -> None:
    client = make_client()
    headers = {**AUTH, "Origin": BASE, "Sec-Fetch-Site": "same-origin"}
    assert client.get("/api/session", headers=headers).status_code == 200


def test_every_response_carries_a_strict_policy() -> None:
    client = make_client()
    for response in (client.get("/"), client.get("/api/session", headers=AUTH)):
        policy = response.headers["content-security-policy"]
        assert "script-src 'self'" in policy
        assert "unsafe-inline" not in policy
        assert "frame-ancestors 'none'" in policy
        assert response.headers["x-frame-options"] == "DENY"
        assert response.headers["referrer-policy"] == "no-referrer"
    assert client.get("/api/session", headers=AUTH).headers["cache-control"] == "no-store"


def test_no_cors_preflight_is_answered() -> None:
    client = make_client()
    response = client.options(
        "/api/keys/anthropic",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "PUT"},
    )
    assert response.status_code == 403
    assert "access-control-allow-origin" not in response.headers


def test_oversized_bodies_are_refused() -> None:
    client = make_client()
    response = client.put("/api/keys/anthropic", headers=AUTH, content=b"x" * 1_000_001)
    assert response.status_code == 413


def test_keys_are_never_returned(memory_keyring: MemoryKeyring) -> None:
    client = make_client()
    key = "sk-ant-" + "api03-" + "k" * 40 + "WXYZ"
    response = client.put("/api/keys/anthropic", headers=AUTH, json={"key": key})
    assert response.status_code == 200
    assert response.json() == {"configured": True, "source": "keychain", "hint": "WXYZ"}
    overview = client.get("/api/models", headers=AUTH).text
    assert key not in overview
    assert ("d3argus-test", "anthropic") in memory_keyring.values
    assert client.delete("/api/keys/anthropic", headers=AUTH).json()["configured"] is False


def test_static_files_cannot_escape_the_interface(tmp_path: Path) -> None:
    static = tmp_path / "static"
    write(static, "index.html", "<!doctype html><title>d3argus</title>")
    write(static, "assets/app.js", "console.log(1)")
    write(tmp_path, "secret.txt", "TOP-SECRET")
    client = make_client(static_dir=static)
    assert client.get("/assets/app.js").status_code == 200
    for attempt in ("/../secret.txt", "/%2e%2e/secret.txt", "/assets/../../secret.txt"):
        assert "TOP-SECRET" not in client.get(attempt).text


# --- egress -------------------------------------------------------------------------------------


def _request(client: httpx2.AsyncClient, url: str) -> None:
    async def go() -> None:
        try:
            await client.get(url)
        finally:
            await client.aclose()

    asyncio.run(go())


def _ok_transport() -> httpx2.MockTransport:
    return httpx2.MockTransport(lambda request: httpx2.Response(200, json={}))


@pytest.mark.parametrize(
    ("provider", "url"),
    [
        ("anthropic", "https://evil.example/v1/messages"),
        ("anthropic", "http://api.anthropic.com/v1/messages"),
        ("anthropic", "https://api.anthropic.com.evil.example/v1"),
        ("openai", "https://api.anthropic.com/v1/models"),
        ("ollama", "http://10.0.0.5:11434/api/tags"),
        ("ollama", "https://127.0.0.1:11434/api/tags"),
        ("ollama", "http://example.com/api/tags"),
        ("lmstudio", "http://192.168.1.20:1234/v1/models"),
        ("lmstudio", "http://lmstudio.example.com:1234/v1/models"),
    ],
)
def test_egress_only_reaches_the_providers_own_host(provider: str, url: str) -> None:
    with pytest.raises(EgressBlockedError):
        _request(http_client(provider, _ok_transport()), url)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("provider", "url"),
    [
        ("anthropic", "https://api.anthropic.com/v1/models"),
        ("openai", "https://api.openai.com/v1/models"),
        ("ollama", "http://127.0.0.1:11434/api/tags"),
        ("ollama", "http://localhost:11434/api/tags"),
        ("lmstudio", "http://127.0.0.1:1234/api/v1/models"),
    ],
)
def test_egress_allows_the_providers_own_host(provider: str, url: str) -> None:
    _request(http_client(provider, _ok_transport()), url)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        (None, "http://127.0.0.1:11434"),
        ("127.0.0.1:9999", "http://127.0.0.1:9999"),
        ("http://localhost:11500", "http://localhost:11500"),
        ("0.0.0.0", "http://127.0.0.1:11434"),  # noqa: S104 - the case under test
        ("http://192.168.1.20:11434", "http://127.0.0.1:11434"),
        ("https://ollama.example.com", "http://127.0.0.1:11434"),
    ],
)
def test_ollama_is_only_reached_on_loopback(env: str | None, expected: str) -> None:
    assert ollama_base_url(env) == expected


@pytest.mark.parametrize(
    ("env", "expected"),
    [
        (None, "http://127.0.0.1:1234"),
        ("http://127.0.0.1:1300", "http://127.0.0.1:1300"),
        ("http://10.0.0.8:1234", "http://127.0.0.1:1234"),
        ("http://127.0.0.1:notaport", "http://127.0.0.1:1234"),
    ],
)
def test_lmstudio_is_only_reached_on_loopback(
    env: str | None, expected: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from d3argus.providers.lmstudio import LMStudio

    if env is None:
        monkeypatch.delenv("D3ARGUS_LMSTUDIO_URL", raising=False)
    else:
        monkeypatch.setenv("D3ARGUS_LMSTUDIO_URL", env)
    assert LMStudio(find=lambda: None).base_url == expected


SYNTHETIC = {
    "aws": "AKIA" + "Z7Q2" + "LM4N8P3X1K5R",
    "github": "ghp_" + "q8W2e4R6t8Y0u2I4o6P8a0S2d4F6g8H0j2K4",
    "stripe": "sk_live_" + "4eC39HqLyjWDarjtT1zdp7dc",
    "anthropic": "sk-ant-" + "api03-" + "Zx9" * 12,
    "slack": "xoxb-" + "2048-4096-" + "AbCdEfGhIjKlMnOp",
    # Assembled at runtime so that secret scanners reading this file do not see a key block.
    "private_key": "-----BEGIN RSA "
    + "PRIVATE KEY-----\nMIIEowIBAAKCAQEA"
    + "q" * 64
    + "\n-----END RSA "
    + "PRIVATE KEY-----",
    "url": "postgres://app:" + "s3cr3t-pass" + "@db.internal:5432/app",
}


@pytest.mark.parametrize("name", sorted(SYNTHETIC))
def test_synthetic_secrets_are_masked_before_egress(name: str) -> None:
    secret = SYNTHETIC[name]
    result = Scrubber().scrub(f"config:\n  value = {secret}\n")
    assert result.redactions >= 1
    core = secret.split("://")[-1] if name == "url" else secret
    assert core[8:] not in result.text


def test_only_providers_may_open_network_connections() -> None:
    """ADR-0006: a single egress point. The listening socket of the dashboard is not egress."""
    outbound = re.compile(
        r"^\s*(?:import|from)\s+(httpx2?|anthropic|requests|aiohttp|urllib\.request|http\.client"
        r"|ftplib|smtplib|websockets?)\b",
        re.MULTILINE,
    )
    root = Path(d3argus.__file__).parent
    offenders = []
    for module in pkgutil.walk_packages([str(root)], prefix="d3argus."):
        path = root.joinpath(*module.name.split(".")[1:])
        source = (
            path.with_suffix(".py") if path.with_suffix(".py").exists() else path / "__init__.py"
        )
        if module.name.startswith("d3argus.providers."):
            continue
        if outbound.search(source.read_text(encoding="utf-8")):
            offenders.append(module.name)
    assert offenders == []
    importlib.import_module("d3argus.providers.egress")


def test_request_and_response_bodies_are_not_stored_in_the_ledger() -> None:
    from d3argus.storage.db import _MIGRATIONS

    columns = _MIGRATIONS[2]
    for word in ("content", "body", "prompt", "message"):
        assert word not in columns
