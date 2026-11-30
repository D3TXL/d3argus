"""Protections for the local dashboard server (threats T-10, T-11 and T-13).

The server listens on 127.0.0.1 only, but any web page the user visits can try to reach it.
This middleware is the boundary:

* **DNS rebinding:** the Host header must be ``127.0.0.1:<port>`` or ``localhost:<port>``.
* **Cross-site requests:** an Origin header, when present, must be the dashboard itself, and
  ``Sec-Fetch-Site: cross-site`` is refused.
* **Authentication:** every ``/api/`` request carries the per-launch token in an
  ``Authorization`` header. Browsers cannot attach it cross-site without a CORS preflight, and
  the server answers no preflight, so this also stops CSRF.
* **Content:** a strict Content Security Policy with no inline script or style, no framing,
  no referrer, and no caching of API responses.
"""

import hmac
import json
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]

MAX_BODY_BYTES = 1_000_000

CSP = (
    "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "font-src 'self'; connect-src 'self'; manifest-src 'self'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)
SECURITY_HEADERS = [
    (b"content-security-policy", CSP.encode()),
    (b"x-content-type-options", b"nosniff"),
    (b"x-frame-options", b"DENY"),
    (b"referrer-policy", b"no-referrer"),
    (b"cross-origin-opener-policy", b"same-origin"),
    (b"cross-origin-resource-policy", b"same-origin"),
    (b"permissions-policy", b"camera=(), microphone=(), geolocation=(), interest-cohort=()"),
]


class LocalOnly:
    def __init__(self, app: ASGIApp, *, token: str, port: int) -> None:
        self.app = app
        self._token = f"Bearer {token}".encode()
        self._hosts = {f"127.0.0.1:{port}".encode(), f"localhost:{port}".encode()}
        self._origins = {f"http://127.0.0.1:{port}".encode(), f"http://localhost:{port}".encode()}

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self.app(scope, receive, send)
            return
        if scope["type"] != "http":
            await send({"type": "websocket.close", "code": 1008})
            return
        headers = {k.lower(): v for k, v in scope.get("headers", [])}
        path: str = scope.get("path", "")

        if headers.get(b"host") not in self._hosts:
            await _reject(send, 403, "This dashboard only answers on its own local address.")
            return
        origin = headers.get(b"origin")
        if origin is not None and origin not in self._origins:
            await _reject(send, 403, "Cross-origin requests are not allowed.")
            return
        if headers.get(b"sec-fetch-site") == b"cross-site":
            await _reject(send, 403, "Cross-site requests are not allowed.")
            return
        if path.startswith("/api/"):
            supplied = headers.get(b"authorization", b"")
            if not hmac.compare_digest(supplied, self._token):
                await _reject(send, 401, "Missing or wrong session token.")
                return
            length = headers.get(b"content-length")
            if length is not None and (not length.isdigit() or int(length) > MAX_BODY_BYTES):
                await _reject(send, 413, "Request body too large.")
                return

        api = path.startswith("/api/")

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                extra = list(SECURITY_HEADERS)
                if api:
                    extra.append((b"cache-control", b"no-store"))
                message["headers"] = [*message.get("headers", []), *extra]
            await send(message)

        await self.app(scope, receive, send_with_headers)


async def _reject(send: Send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send(
        {
            "type": "http.response.start",
            "status": status,
            "headers": [
                (b"content-type", b"application/json"),
                (b"content-length", str(len(body)).encode()),
                *SECURITY_HEADERS,
                (b"cache-control", b"no-store"),
            ],
        },
    )
    await send({"type": "http.response.body", "body": body})
