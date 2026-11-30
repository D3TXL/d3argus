"""The dashboard in a real browser, against a real server and real audits.

Opt-in: set D3ARGUS_E2E=1 and build the interface first (``npm run build`` in web/). CI runs these
in their own job with Playwright's Chromium; locally an installed Chrome is used if present.
"""

import os
import re
import secrets
import threading
import time
from collections.abc import Iterator
from importlib.resources import files
from pathlib import Path
from typing import Any

import pytest
import uvicorn

from d3argus.api.app import Settings, create_app
from d3argus.api.server import bind
from d3argus.appdirs import resolve_app_dirs
from d3argus.providers.keys import KeyStore
from d3argus.providers.lmstudio import LMStudio
from d3argus.providers.ollama import Ollama
from tests.dashboard import FakeLms, FakeStudio, ScriptedChat, fake_ollama_transport
from tests.fakes import Hit
from tests.helpers import write
from tests.integration.test_dashboard import fake_runner

STATIC = Path(str(files("d3argus") / "api" / "static"))

pytestmark = [
    pytest.mark.skipif(os.environ.get("D3ARGUS_E2E") != "1", reason="set D3ARGUS_E2E=1"),
    pytest.mark.skipif(not (STATIC / "index.html").is_file(), reason="interface not built"),
    pytest.mark.usefixtures("memory_keyring"),
]

XSS = '<img src=x onerror="window.__pwned=1">'
REPLY = (
    "Start with [F1]: rotate the token, then fix [F2]. "
    "<script>window.__pwned=2</script> [docs](javascript:window.__pwned=3)"
)


class Running:
    def __init__(self, base: str, token: str, chat: ScriptedChat) -> None:
        self.base = base
        self.token = token
        self.chat = chat

    @property
    def url(self) -> str:
        return f"{self.base}/#token={self.token}"


@pytest.fixture
def server() -> Iterator[Running]:
    sock = bind(0)
    port = sock.getsockname()[1]
    token = secrets.token_urlsafe(32)
    chat = ScriptedChat("ollama", reply=REPLY)
    studio = FakeStudio()
    ollama = fake_ollama_transport()  # one instance, so downloads are remembered
    hits = [Hit("app.py", 1), Hit("app.py", 2, rule=XSS)]
    settings = Settings(
        dirs=resolve_app_dirs(),
        token=token,
        port=port,
        keys=KeyStore(service="d3argus-e2e"),
        provider_factory=lambda name: chat,
        ollama_factory=lambda: Ollama("http://127.0.0.1:11434", ollama),
        lmstudio_factory=lambda: LMStudio(
            "http://127.0.0.1:1234", studio.transport(), cli="/opt/lms", runner=FakeLms()
        ),
        runner=fake_runner(hits),
    )
    server = uvicorn.Server(
        uvicorn.Config(create_app(settings), log_level="warning", lifespan="off")
    )
    thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
    thread.start()
    deadline = time.time() + 10
    while not server.started and time.time() < deadline:
        time.sleep(0.05)
    try:
        yield Running(f"http://127.0.0.1:{port}", token, chat)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
        sock.close()


@pytest.fixture
def page(server: Running) -> Iterator[Any]:
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as playwright:
        try:
            browser = playwright.chromium.launch()
        except Exception:  # noqa: BLE001 - fall back to an installed Chrome
            try:
                browser = playwright.chromium.launch(channel="chrome")
            except Exception as exc:  # noqa: BLE001
                pytest.skip(f"no browser available: {exc}")
        context = browser.new_context(viewport={"width": 1400, "height": 900})
        page = context.new_page()
        errors: list[str] = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.on(
            "console",
            lambda message: (
                errors.append(message.text)
                if message.type == "error" and "Content Security Policy" in message.text
                else None
            ),
        )
        yield page
        assert errors == [], errors
        browser.close()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "shop"
    write(root, "app.py", "import os\nos.system(input())\n")
    return root


def run_audit_from_the_interface(page: Any, server: Running, repo: Path) -> None:
    page.goto(server.url)
    page.get_by_text("Welcome to d3argus").wait_for()
    assert "token=" not in page.url  # the token leaves the address bar at once
    page.get_by_label("Repository folder").fill(str(repo))
    page.get_by_text("I am allowed to audit this code").click()
    page.get_by_role("button", name="Run audit").click()
    # On the welcome page the results replace the form as soon as the audit finishes.
    page.get_by_text("Blocked").first.wait_for(timeout=20_000)


def test_audit_explore_and_chat(page: Any, server: Running, repo: Path) -> None:
    run_audit_from_the_interface(page, server, repo)

    page.get_by_role("link", name="Findings").click()
    page.get_by_text("2 of 2 shown").wait_for()
    page.get_by_role("row").nth(1).click()
    page.get_by_text("What was found").wait_for()
    page.keyboard.press("Escape")
    page.get_by_text("What was found").wait_for(state="hidden")

    page.get_by_role("link", name="Attack surface").click()
    page.get_by_text("No routes found").wait_for()

    page.get_by_role("link", name="Chat").click()
    page.get_by_role("button", name="What should I fix first, and why?").click()
    citation = page.get_by_role("button", name="F1")
    citation.wait_for()
    assert "<audit>" in server.chat.requests[0].system
    citation.click()
    page.get_by_text("What was found").wait_for()


def test_untrusted_text_is_never_markup(page: Any, server: Running, repo: Path) -> None:
    run_audit_from_the_interface(page, server, repo)
    page.get_by_role("link", name="Findings").click()
    page.get_by_text(XSS, exact=False).first.wait_for()  # shown as text
    page.get_by_role("link", name="Chat").click()
    page.get_by_role("button", name="What should I fix first, and why?").click()
    page.get_by_role("button", name="F2").wait_for()
    assert page.evaluate("window.__pwned") is None
    assert page.locator('a[href^="javascript"]').count() == 0
    assert page.locator("img[src='x']").count() == 0


def test_keyboard_only_navigation(page: Any, server: Running, repo: Path) -> None:
    run_audit_from_the_interface(page, server, repo)
    page.get_by_role("link", name="Findings").focus()
    page.keyboard.press("Enter")
    page.get_by_text("2 of 2 shown").wait_for()
    page.get_by_role("row").nth(1).focus()
    page.keyboard.press("Enter")
    page.get_by_role("button", name="Close details").wait_for()
    page.keyboard.press("Enter")  # the close button has focus when the panel opens
    page.get_by_text("What was found").wait_for(state="hidden")


def test_without_a_token_nothing_loads(page: Any, server: Running) -> None:
    page.goto(server.base + "/overview")
    page.get_by_text("Open the dashboard from your terminal").wait_for()
    status = page.evaluate("fetch('/api/scans').then(r => r.status)")
    assert status == 401


def test_models_page_lists_and_downloads(page: Any, server: Running) -> None:
    page.goto(server.url)
    page.get_by_role("link", name="Models").click()
    page.get_by_text("llama3.2:3b").first.wait_for()
    page.get_by_role("textbox", name="Download a model").fill("qwen2.5-coder:7b")
    page.get_by_role("button", name="Download", exact=True).click()
    page.get_by_text("ready").wait_for()
    page.get_by_text("qwen2.5-coder:7b").first.wait_for()


def test_live_operation_command_center_and_palette(page: Any, server: Running, repo: Path) -> None:
    run_audit_from_the_interface(page, server, repo)
    page.get_by_role("link", name="Audits").click()
    page.get_by_text("Operations log").wait_for()  # the finished operation stays on screen
    page.get_by_text("Cartographer").first.wait_for()
    page.get_by_role("link", name="Command center").click()
    page.get_by_text("Finding ladder").wait_for()
    page.get_by_role("button", name=re.compile(r"^F1")).wait_for()
    assert page.locator("canvas").count() == 1
    page.keyboard.press("Control+k")
    page.get_by_role("dialog", name="Command palette").wait_for()
    page.keyboard.type("models")
    page.keyboard.press("Enter")
    page.get_by_text("On this computer", exact=True).wait_for()
    page.get_by_text("Qwen3 30B A3B Instruct 2507").wait_for()  # LM Studio, from the fake server


def test_model_catalog_downloads_and_toolbox_lists_tools(page: Any, server: Running) -> None:
    page.goto(server.url)
    page.get_by_role("link", name="Models").click()
    page.get_by_role("button", name="Download Foundation-Sec 1.1 8B Instruct").click()
    page.get_by_text("downloaded").first.wait_for()  # the fake Ollama now lists it
    page.get_by_role("tab", name="Security").click()
    assert page.get_by_role("button", name=re.compile("^Download Qwen")).count() == 0
    page.get_by_role("link", name="Toolbox").click()
    page.get_by_role("heading", name="Gitleaks").wait_for()
    page.get_by_text("USED BY AUDITS").first.wait_for()
    page.get_by_role("tab", name="Not installed").click()
