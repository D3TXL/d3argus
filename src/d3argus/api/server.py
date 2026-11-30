"""Start the dashboard on a loopback socket: in the foreground for the browser, or on a thread
for the desktop app."""

import secrets
import socket
import threading
import time
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass

import uvicorn

from d3argus.api.app import Settings, create_app
from d3argus.appdirs import AppDirs

HOST = "127.0.0.1"


def bind(port: int) -> socket.socket:
    """Bind the listening socket first, so the Host check knows the real port."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind((HOST, port))
    sock.listen(64)
    sock.set_inheritable(False)
    return sock


def _server(app: object) -> uvicorn.Server:
    config = uvicorn.Config(
        app,  # type: ignore[arg-type]
        log_level="warning",
        access_log=False,
        server_header=False,
        date_header=False,
        lifespan="off",
    )
    return uvicorn.Server(config)


@dataclass
class Background:
    """A dashboard server running on a daemon thread (used by the desktop app)."""

    url: str
    server: uvicorn.Server
    thread: threading.Thread
    sock: socket.socket

    def stop(self) -> None:
        self.server.should_exit = True
        self.thread.join(timeout=5)
        self.sock.close()


def start_background(dirs: AppDirs, *, port: int = 0, wait: float = 10.0) -> Background:
    sock = bind(port)
    actual = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    server = _server(create_app(Settings(dirs=dirs, token=token, port=actual)))
    thread = threading.Thread(
        target=server.run, kwargs={"sockets": [sock]}, name="d3argus-server", daemon=True
    )
    thread.start()
    deadline = time.monotonic() + wait
    while not server.started and thread.is_alive() and time.monotonic() < deadline:
        time.sleep(0.02)
    if not server.started:
        server.should_exit = True
        sock.close()
        raise OSError("the local server did not start")
    return Background(f"http://{HOST}:{actual}/#token={token}", server, thread, sock)


def serve(
    dirs: AppDirs,
    *,
    port: int = 0,
    open_browser: bool = True,
    announce: Callable[[str], None] = print,
) -> None:
    sock = bind(port)
    actual = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    app = create_app(Settings(dirs=dirs, token=token, port=actual))
    # The token travels in the URL fragment: browsers never send fragments to the server,
    # never put them in Referer headers, and the page removes it from the address bar.
    url = f"http://{HOST}:{actual}/#token={token}"
    announce(url)
    server = _server(app)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.run(sockets=[sock])
    finally:
        sock.close()
