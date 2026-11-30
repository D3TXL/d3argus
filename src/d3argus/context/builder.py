"""Build the application context from an audit snapshot.

Frameworks are detected from manifests (``package.json``, ``pyproject.toml``, requirements files)
and from imports. Source files are parsed, never imported or executed. Test code is skipped so
that a test server does not show up as part of the application's attack surface.
"""

import json
import posixpath
import re
import time
from dataclasses import dataclass, field
from pathlib import Path

from d3argus.context import javascript as js
from d3argus.context import python as py
from d3argus.context.model import ApplicationContext, DetectedFramework, Route
from d3argus.workspace.manifest import SnapshotManifest

MAX_FILE_BYTES = 1_000_000
MAX_FILES = 20_000
MAX_ROUTES = 5_000

_TEST_PATH = re.compile(
    r"(^|/)(__tests__|__mocks__|tests?|spec|specs|e2e|cypress|playwright|fixtures?|examples?)/"
    r"|\.(test|spec|stories)\.[cm]?[jt]sx?$|(^|/)(test_[^/]*|[^/]*_test|conftest)\.py$",
)
_SKIP_JS = re.compile(r"\.d\.ts$|\.min\.js$|(^|/)(dist|build|out|\.next|coverage)/")
_REQUIREMENT = re.compile(r"^\s*fastapi\b", re.IGNORECASE | re.MULTILINE)


@dataclass
class _Project:
    root: str
    """Directory of the package.json, '' for the repository root."""
    next: bool = False
    express: bool = False


@dataclass
class _State:
    frameworks: dict[str, DetectedFramework] = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)
    parsed: int = 0

    def detect(self, name: str, evidence: str) -> None:
        self.frameworks.setdefault(name, DetectedFramework(name=name, evidence=evidence))


def _read(tree: Path, path: str, size: int) -> bytes | None:
    if size > MAX_FILE_BYTES:
        return None
    try:
        return (tree / path).read_bytes()
    except OSError:
        return None


def _package_json(tree: Path, path: str, size: int, state: _State) -> _Project | None:
    data = _read(tree, path, size)
    if data is None:
        return None
    try:
        package = json.loads(data)
    except (ValueError, RecursionError):
        state.errors.append(f"{path}: not valid JSON")
        return None
    if not isinstance(package, dict):
        return None
    deps: dict[str, object] = {}
    for key in ("dependencies", "devDependencies", "peerDependencies"):
        section = package.get(key)
        if isinstance(section, dict):
            deps.update(section)
    project = _Project(root=posixpath.dirname(path))
    if "next" in deps:
        project.next = True
        state.detect("nextjs", f"{path} depends on next {deps['next']}")
    if "express" in deps:
        project.express = True
        state.detect("express", f"{path} depends on express {deps['express']}")
    return project if (project.next or project.express) else None


def _owner(path: str, projects: list[_Project]) -> _Project | None:
    best: _Project | None = None
    for project in projects:
        prefix = f"{project.root}/" if project.root else ""
        if path.startswith(prefix) and (best is None or len(project.root) > len(best.root)):
            best = project
    return best


def _inner(path: str, project: _Project) -> str:
    inner = path[len(project.root) + 1 :] if project.root else path
    return inner.removeprefix("src/")


def build_context(tree: Path, manifest: SnapshotManifest) -> ApplicationContext:
    started = time.monotonic()
    state = _State()
    files = sorted(manifest.files, key=lambda f: f.path)

    projects = [
        project
        for entry in files
        if posixpath.basename(entry.path) == "package.json" and "node_modules/" not in entry.path
        if (project := _package_json(tree, entry.path, entry.size, state)) is not None
    ]
    for entry in files:
        name = posixpath.basename(entry.path)
        if name == "pyproject.toml" or (name.startswith("requirements") and name.endswith(".txt")):
            data = _read(tree, entry.path, entry.size)
            if data and _REQUIREMENT.search(
                data.decode("utf-8", errors="replace").replace('"', "\n")
            ):
                state.detect("fastapi", f"{entry.path} lists fastapi")

    routes: list[Route] = []
    middleware: dict[str, js.Middleware] = {}
    express_files: dict[str, js.ExpressFile] = {}
    next_routes: dict[str, list[Route]] = {}
    modules: list[py.PyModule] = []

    candidates = [
        e for e in files if e.path.endswith((*js.SUFFIXES, ".py")) and not _TEST_PATH.search(e.path)
    ][:MAX_FILES]
    for entry in candidates:
        if entry.path.endswith(".py"):
            data = _read(tree, entry.path, entry.size)
            if data is None:
                continue
            module_tree = py.parse(entry.path, data)
            state.parsed += 1
            if module_tree is None:
                state.errors.append(f"{entry.path}: could not be parsed as Python")
                continue
            module = py.scan_module(entry.path, module_tree)
            if module.imports_fastapi or module.apps or module.routers:
                modules.append(module)
            if module.imports_fastapi:
                state.detect("fastapi", f"{entry.path} imports fastapi")
            continue

        project = _owner(entry.path, projects)
        if project is None or _SKIP_JS.search(entry.path):
            continue
        data = _read(tree, entry.path, entry.size)
        if data is None:
            continue
        root = js.parse(entry.path, data)
        state.parsed += 1
        if root is None:
            continue
        if root.has_error and len(data) > 0:
            state.errors.append(f"{entry.path}: parsed with syntax errors")
        if project.next:
            inner = _inner(entry.path, project)
            if js.is_middleware(inner):
                middleware[project.root] = js.nextjs_middleware(entry.path, root)
            else:
                found = js.nextjs_routes(entry.path, root, inner)
                if found:
                    next_routes.setdefault(project.root, []).extend(found)
        if project.express and (info := js.express_file(entry.path, root)) is not None:
            express_files[entry.path] = info

    for project_root, found in next_routes.items():
        routes.extend(js.apply_middleware(found, middleware.get(project_root)))
    routes.extend(js.express_routes(express_files))
    if modules:
        routes.extend(py.fastapi_routes(modules))

    routes.sort(key=lambda r: (r.path, r.method, r.handler.path, r.handler.line))
    notes = [
        "Routes, guards and data access are recovered by parsing; nothing was executed.",
        "A guard means an authentication or authorization check was found on the path to the "
        "handler, not that it is correct.",
    ]
    if len(candidates) >= MAX_FILES:
        notes.append(f"Only the first {MAX_FILES:,} source files were parsed.")
    if len(routes) > MAX_ROUTES:
        notes.append(f"{len(routes):,} routes were found; only the first {MAX_ROUTES:,} are kept.")
        routes = routes[:MAX_ROUTES]
    notes.append(f"Built in {int((time.monotonic() - started) * 1000)} ms.")
    return ApplicationContext(
        frameworks=sorted(state.frameworks.values(), key=lambda f: f.name),
        routes=routes,
        files_parsed=state.parsed,
        parse_errors=state.errors[:100],
        notes=notes,
    )
