"""Start the dashboard on a loopback socket and open it in the browser."""

import secrets
import socket
import threading
import webbrowser
from collections.abc import Callable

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
    config = uvicorn.Config(
        app,
        log_level="warning",
        access_log=False,
        server_header=False,
        date_header=False,
        lifespan="off",
    )
    server = uvicorn.Server(config)
    if open_browser:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        server.run(sockets=[sock])
    finally:
        sock.close()
