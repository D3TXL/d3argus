"""The context engine reads attacker-controlled code: parse it, never run it, stay bounded."""

from pathlib import Path

from rich.console import Console

from d3argus.cli.render import render_routes
from d3argus.config.models import ScopeConfig
from d3argus.context.builder import MAX_FILE_BYTES, build_context
from d3argus.context.model import MAX_TEXT, ApplicationContext
from d3argus.workspace.walker import build_manifest
from tests.helpers import write

PACKAGE = '{"dependencies": {"express": "5.0.1", "next": "15.0.0"}}\n'


def context_of(root: Path) -> ApplicationContext:
    return build_context(root, build_manifest(root, ScopeConfig()))


def test_code_is_never_imported_or_executed(repo: Path, tmp_path: Path) -> None:
    marker = tmp_path / "executed"
    write(repo, "pyproject.toml", '[project]\ndependencies = ["fastapi"]\n')
    write(
        repo,
        "main.py",
        f"from fastapi import FastAPI\nopen({str(marker)!r}, 'w').write('x')\n"
        "app = FastAPI()\n\n@app.get('/x')\ndef x(): ...\n",
    )
    write(repo, "package.json", PACKAGE)
    write(repo, "server.js", f"require('fs').writeFileSync({str(marker)!r}, 'x');\n")
    context = context_of(repo)
    assert [r.path for r in context.routes] == ["/x"]
    assert not marker.exists()


def test_pathological_nesting_does_not_crash(repo: Path) -> None:
    write(repo, "pyproject.toml", '[project]\ndependencies = ["fastapi"]\n')
    chain = "a" + ".b" * 20_000
    write(repo, "deep.py", f"from fastapi import FastAPI\napp = FastAPI()\nx = {chain}\n")
    write(repo, "nested.py", "x = " + "(" * 5_000 + "1" + ")" * 5_000 + "\n")
    write(repo, "package.json", PACKAGE)
    write(repo, "deep.js", "const x = " + "[" * 20_000 + "]" * 20_000 + ";\n")
    context = context_of(repo)
    assert any("nested.py" in error for error in context.parse_errors)


def test_names_are_bounded_and_large_files_skipped(repo: Path) -> None:
    write(repo, "package.json", PACKAGE)
    long_path = "/" + "a" * 5_000
    write(
        repo,
        "server.js",
        f'const app = require("express")();\nconst express = require("express");\n'
        f'const api = express();\napi.get("{long_path}", (req, res) => res.end());\n',
    )
    padding = "// " + "x" * (MAX_FILE_BYTES + 10) + "\n"
    write(
        repo,
        "big.js",
        'const express = require("express");\nconst big = express();\n'
        f'big.get("/hidden", (req, res) => res.end());\n{padding}',
    )
    context = context_of(repo)
    assert [len(r.path) for r in context.routes] == [MAX_TEXT]
    assert all(r.path != "/hidden" for r in context.routes)


def test_binary_and_invalid_utf8_sources_are_tolerated(repo: Path) -> None:
    write(repo, "package.json", PACKAGE)
    write(repo, "app/api/x/route.ts", b"\xff\xfe export function GET() {} \x80\xc3")
    write(repo, "broken.json/package.json", b"{not json")
    context = context_of(repo)
    assert context.files_parsed >= 1


def test_route_names_cannot_inject_terminal_sequences(repo: Path) -> None:
    write(repo, "pyproject.toml", '[project]\ndependencies = ["fastapi"]\n')
    write(
        repo,
        "main.py",
        "from fastapi import FastAPI\napp = FastAPI()\n\n"
        '@app.post("/\\x1b[31mred\\x1b]8;;http://evil\\x07")\ndef x(): ...\n',
    )
    console = Console(record=True, force_terminal=True, width=200)
    render_routes(console, context_of(repo), only_unguarded=False)
    output = console.export_text(styles=False)
    assert "\x1b]8;;" not in output
    assert "\x1b[31mred" not in output
