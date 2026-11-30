"""d3argus as a desktop application: the dashboard in a native window.

The window is the operating system's own web view (WebKit on macOS, WebView2 on Windows, GTK or
Qt on Linux) through pywebview, so there is no bundled browser. It talks to the same local server
as ``d3argus dashboard``, on 127.0.0.1 with a per-launch token, and keeps every protection of the
browser version. The only addition is a native folder picker, the single function the page may
call on the Python side.
"""

import os
import sys
from importlib.resources import files
from pathlib import Path
from typing import Any

from d3argus.appdirs import AppDirs
from d3argus.errors import ConfigError

TITLE = "d3argus"
PAGES = (
    "command",
    "overview",
    "audits",
    "findings",
    "surface",
    "chat",
    "models",
    "activity",
    "tools",
    "settings",
)
BACKGROUND = "#07090d"
_window: list[Any] = []


class Bridge:
    """What the page can ask of the desktop shell. Kept to a folder picker on purpose: anything
    exposed here is reachable from JavaScript in the window."""

    def choose_folder(self) -> str | None:
        import webview

        if not _window:
            return None
        chosen = _window[0].create_file_dialog(webview.FileDialog.FOLDER)
        return str(chosen[0]) if chosen else None


def _icon() -> str | None:
    path = Path(str(files("d3argus") / "desktop" / "icon.png"))
    return str(path) if path.is_file() else None


def _macos_chrome(window: Any) -> None:
    """Content under a transparent title bar with the traffic lights kept, in dark appearance,
    like other modern Mac apps. Purely cosmetic; skipped if the native APIs are missing."""
    try:
        import AppKit
        from PyObjCTools import AppHelper
    except ImportError:
        return

    def apply() -> None:
        native = window.native
        if native is None:
            return
        AppKit.NSApp.setAppearance_(
            AppKit.NSAppearance.appearanceNamed_("NSAppearanceNameDarkAqua")
        )
        native.setStyleMask_(native.styleMask() | AppKit.NSWindowStyleMaskFullSizeContentView)
        native.setTitlebarAppearsTransparent_(True)
        native.setTitleVisibility_(AppKit.NSWindowTitleHidden)
        native.setBackgroundColor_(
            AppKit.NSColor.colorWithRed_green_blue_alpha_(0.035, 0.047, 0.067, 1)
        )
        # pywebview paints the title bar's own view; clear it so the page shows through.
        frame_view = native.contentView().superview()
        for view in frame_view.subviews() if frame_view is not None else []:
            if "Titlebar" in str(view.className()) and view.respondsToSelector_(
                "setBackgroundColor:"
            ):
                view.setBackgroundColor_(AppKit.NSColor.clearColor())

    AppHelper.callAfter(apply)


def run_app(dirs: AppDirs, *, page: str | None = None, debug: bool = False) -> None:
    try:
        import webview
    except ImportError:
        raise ConfigError(
            "the desktop app needs pywebview: install d3argus with the desktop extra, "
            "for example `pipx install 'd3argus[desktop]'`"
        ) from None
    from d3argus.api.server import start_background

    running = start_background(dirs)
    try:
        # ?shell=desktop tells the page to leave room for the window controls; the token stays in
        # the fragment, which is never sent to the server.
        address, _, fragment = running.url.partition("#")
        if page in PAGES:
            address = f"{address.rstrip('/')}/{page}"
        window = webview.create_window(
            TITLE,
            url=f"{address}?shell=desktop#{fragment}",
            js_api=Bridge(),
            width=1440,
            height=900,
            min_size=(1100, 700),
            background_color=BACKGROUND,
            text_select=True,
        )
        if window is None:
            return
        _window.append(window)
        if sys.platform == "darwin":
            window.events.before_show += lambda: _macos_chrome(window)
        webview.start(debug=debug, private_mode=True, icon=_icon())
    finally:
        _window.clear()
        running.stop()


# Apps opened from the Finder get a minimal PATH (/usr/bin:/bin:/usr/sbin:/sbin), without the
# places where the scanners are usually installed. These are the standard locations; nothing
# from a repository or a configuration file can add to them.
_TOOL_DIRS = ("/opt/homebrew/bin", "/usr/local/bin", "~/.local/bin", "~/go/bin", "~/.cargo/bin")


def _tool_path(current: str) -> str:
    parts = [p for p in current.split(os.pathsep) if p]
    for candidate in (Path(d).expanduser() for d in _TOOL_DIRS):
        if str(candidate) not in parts and candidate.is_dir():
            parts.append(str(candidate))
    return os.pathsep.join(parts)


def main() -> None:
    """Entry point of the packaged application (d3argus.app)."""
    from d3argus.appdirs import ensure_private_dir, resolve_app_dirs

    if getattr(sys, "frozen", False):
        os.environ["PATH"] = _tool_path(os.environ.get("PATH", ""))
    page = None
    if "--page" in sys.argv[1:-1]:
        page = sys.argv[sys.argv.index("--page") + 1]
    dirs = resolve_app_dirs()
    ensure_private_dir(dirs.data_dir)
    run_app(dirs, page=page)
