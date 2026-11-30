# PyInstaller recipe for d3argus.app (macOS). Build with packaging/macos/build.sh.
# -*- mode: python -*-
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

from d3argus import __version__

HERE = Path(SPECPATH)  # noqa: F821 - provided by PyInstaller

datas, binaries, hidden = [], [], []
for package in (
    "d3argus",
    "webview",
    "tree_sitter",
    "tree_sitter_javascript",
    "tree_sitter_typescript",
    "keyring",
):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h
hidden += collect_submodules("uvicorn")
hidden += ["keyring.backends.macOS"]

analysis = Analysis(  # noqa: F821
    [str(HERE / "launcher.py")],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    excludes=["tkinter", "pytest", "hypothesis", "playwright"],
    noarchive=False,
)
pyz = PYZ(analysis.pure)  # noqa: F821
exe = EXE(  # noqa: F821
    pyz,
    analysis.scripts,
    [],
    exclude_binaries=True,
    name="d3argus",
    console=False,
    argv_emulation=False,
    strip=False,
    upx=False,
)
coll = COLLECT(exe, analysis.binaries, analysis.datas, name="d3argus", strip=False, upx=False)  # noqa: F821
app = BUNDLE(  # noqa: F821
    coll,
    name="d3argus.app",
    icon=str(HERE / "d3argus.icns"),
    bundle_identifier="io.github.d3txl.d3argus",
    version=__version__,
    info_plist={
        "CFBundleDisplayName": "d3argus",
        "CFBundleName": "d3argus",
        "CFBundleShortVersionString": __version__,
        "LSMinimumSystemVersion": "13.0",
        "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.developer-tools",
        "NSHumanReadableCopyright": "MIT License",
    },
)
