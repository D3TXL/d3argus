"""Command-line interface. A thin layer: parsing, confirmation and rendering only."""

import json
import os
import platform
import shutil
import sys
import tempfile
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any

import typer
from rich import box
from rich.table import Table
from rich.text import Text

from d3argus import __version__
from d3argus.appdirs import AppDirs, ensure_private_dir, resolve_app_dirs
from d3argus.cli.render import (
    make_console,
    render_findings,
    render_manifest,
    render_report,
    render_routes,
    render_scans,
)
from d3argus.config.loader import LoadedConfig, load_user_config
from d3argus.config.template import USER_CONFIG_TEMPLATE
from d3argus.context.builder import build_context
from d3argus.engine.audit import AuditOptions, run_audit
from d3argus.errors import ConfigError, D3argusError, ScopeError
from d3argus.exitcodes import ExitCode
from d3argus.policy.release_gate import Verdict
from d3argus.process import run_probe
from d3argus.storage.db import Storage
from d3argus.text import safe_text
from d3argus.workspace.fsio import PosixBackend, default_backend
from d3argus.workspace.root import validate_root
from d3argus.workspace.walker import build_manifest

out = make_console()
err = make_console(stderr=True)

app = typer.Typer(
    name="d3argus",
    help="Evidence-first security audits for your codebase.",
    add_completion=False,
    no_args_is_help=True,
    pretty_exceptions_enable=False,
    context_settings={"help_option_names": ["-h", "--help"]},
)


class OutputFormat(StrEnum):
    TEXT = "text"
    JSON = "json"


ConfigOption = Annotated[
    Path | None,
    typer.Option("--config", "-c", help="Configuration file to use instead of the user default."),
]


def _version_callback(value: bool) -> None:
    if value:
        out.print(f"d3argus {__version__}")
        raise typer.Exit


@app.callback()
def _root(
    _version: Annotated[
        bool,
        typer.Option("--version", callback=_version_callback, is_eager=True, help="Show version."),
    ] = False,
) -> None:
    """Evidence-first security audits for your codebase."""


@app.command()
def version() -> None:
    """Show the d3argus version."""
    out.print(f"d3argus {__version__}")


# --- doctor --------------------------------------------------------------------------------------

_TOOLS: list[tuple[str, list[str], dict[str, str]]] = [
    ("gitleaks", ["gitleaks", "version"], {}),
    ("osv-scanner", ["osv-scanner", "--version"], {}),
    ("trivy", ["trivy", "--version"], {}),
    ("opengrep", ["opengrep", "--version"], {}),
    (
        "semgrep",
        ["semgrep", "--version"],
        {"SEMGREP_ENABLE_VERSION_CHECK": "0", "SEMGREP_SEND_METRICS": "off"},
    ),
]


def _status(text: str, style: str) -> Text:
    return Text(text, style=style)


@app.command()
def doctor(config: ConfigOption = None) -> None:
    """Check the environment d3argus runs in."""
    dirs = resolve_app_dirs()
    table = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False, header_style="bold")
    table.add_column("Check")
    table.add_column("Status")
    table.add_column("Details", overflow="fold")
    failed = False

    py = sys.version_info
    table.add_row("Python", _status("ok", "green"), f"{py.major}.{py.minor}.{py.micro}")
    table.add_row("Platform", _status("ok", "green"), platform.platform(terse=True))
    isolation = (
        "descriptor-relative reads with O_NOFOLLOW"
        if isinstance(default_backend(), PosixBackend)
        else "path-based fallback (see threat model, T-02)"
    )
    table.add_row("File isolation", _status("ok", "green"), isolation)

    try:
        loaded = load_user_config(config, dirs)
        source = str(loaded.source) if loaded.source else "built-in defaults"
        table.add_row("Configuration", _status("ok", "green"), Text(safe_text(source)))
    except ConfigError as exc:
        failed = True
        table.add_row("Configuration", _status("error", "red"), Text(safe_text(str(exc))))

    if dirs.data_dir.is_dir():
        mode = dirs.data_dir.stat().st_mode & 0o777
        private = os.name != "posix" or not mode & 0o077
        status = _status("ok", "green") if private else _status("warn", "yellow")
        detail = f"{dirs.data_dir} ({oct(mode)})" if os.name == "posix" else str(dirs.data_dir)
        table.add_row("Data directory", status, Text(safe_text(detail)))
    else:
        table.add_row(
            "Data directory",
            _status("info", "cyan"),
            Text(f"{safe_text(str(dirs.data_dir))} (not created yet; run d3argus init)"),
        )

    git = run_probe(
        ["git", "--version"],
        extra_env={"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull},
    )
    if git is None:
        table.add_row("git", _status("missing", "yellow"), "needed for history scanning")
    else:
        table.add_row("git", _status("ok", "green"), Text(safe_text(git.first_line)))

    for name, argv, env in _TOOLS:
        probe = run_probe(argv, extra_env=env)
        if probe is None:
            table.add_row(name, _status("not installed", "dim"), "not used by this version yet")
        else:
            detail = probe.first_line or "installed (version unknown)"
            table.add_row(name, _status("found", "green"), Text(safe_text(detail)))

    out.print(table)
    if failed:
        raise typer.Exit(ExitCode.CONFIG_ERROR)


# --- init ----------------------------------------------------------------------------------------


def _write_private(path: Path, content: str, *, overwrite: bool) -> None:
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if overwrite else os.O_EXCL)
    flags |= getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_CLOEXEC", 0)
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)


@app.command()
def init(
    force: Annotated[
        bool, typer.Option("--force", help="Overwrite an existing configuration file.")
    ] = False,
) -> None:
    """Create the user configuration file and private data directory."""
    dirs = resolve_app_dirs()
    ensure_private_dir(dirs.config_dir)
    ensure_private_dir(dirs.data_dir)
    target = dirs.config_file
    if target.exists() and not force:
        out.print(Text(f"Configuration already exists: {safe_text(str(target))}"))
        out.print("Use --force to replace it with the defaults.")
        return
    _write_private(target, USER_CONFIG_TEMPLATE, overwrite=force)
    out.print(Text(f"Wrote {safe_text(str(target))}"))
    out.print(Text(f"Data directory: {safe_text(str(dirs.data_dir))}"))


# --- scan ----------------------------------------------------------------------------------------


def _confirm_authorization(root: Path, authorized: bool) -> None:
    if authorized:
        return
    if not sys.stdin.isatty():
        raise ScopeError(
            "audit authorization was not confirmed; pass --authorized in non-interactive runs",
        )
    prompt = f"Do you have permission to audit {safe_text(str(root))}?"
    if not typer.confirm(prompt, default=False):
        raise ScopeError("audit authorization was not confirmed")


def _check_output_path(path: Path, root: Path) -> Path:
    target = path.expanduser().resolve()
    if target.is_relative_to(root):
        raise ScopeError("refusing to write inside the audited repository; it is read-only")
    return target


@app.command()
def scan(
    path: Annotated[Path, typer.Argument(help="Repository or directory to audit.")],
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help="Show what would be analyzed. Nothing is copied or sent."),
    ] = False,
    update_advisories: Annotated[
        bool,
        typer.Option(
            "--update-advisories",
            help="Download the latest advisory databases before matching (network).",
        ),
    ] = False,
    history: Annotated[
        bool,
        typer.Option("--history/--no-history", help="Scan git history for secrets."),
    ] = True,
    report_out: Annotated[
        Path | None,
        typer.Option("--report-out", help="Also write the JSON report to this file."),
    ] = None,
    authorized: Annotated[
        bool,
        typer.Option("--authorized", help="Confirm you are allowed to audit this code."),
    ] = False,
    config: ConfigOption = None,
    output_format: Annotated[
        OutputFormat, typer.Option("--format", "-f", help="Output format.")
    ] = OutputFormat.TEXT,
    manifest_out: Annotated[
        Path | None,
        typer.Option("--manifest-out", help="Also write the manifest as JSON to this file."),
    ] = None,
) -> None:
    """Audit a local repository."""
    dirs = resolve_app_dirs()
    loaded: LoadedConfig = load_user_config(config, dirs)
    root = validate_root(path)
    if not dry_run:
        report_target = _check_output_path(report_out, root) if report_out else None
        _confirm_authorization(root, authorized)
        _audit(root, loaded, dirs, update_advisories, history, report_target, output_format)
        return
    target = _check_output_path(manifest_out, root) if manifest_out else None
    _confirm_authorization(root, authorized)

    manifest = build_manifest(root, loaded.config.scope)
    document = manifest.model_dump_json(indent=2)
    if target is not None:
        _write_private(target, document + "\n", overwrite=True)
    if output_format is OutputFormat.JSON:
        sys.stdout.write(document + "\n")
    else:
        render_manifest(out, manifest)
        if target is not None:
            out.print(Text(f"\nManifest written to {safe_text(str(target))}"))
    if manifest.truncated:
        raise typer.Exit(ExitCode.INCOMPLETE)


@app.command()
def routes(
    path: Annotated[Path, typer.Argument(help="Repository or directory to map.")],
    unguarded: Annotated[
        bool, typer.Option("--unguarded", help="Only show routes where no guard was found.")
    ] = False,
    authorized: Annotated[
        bool,
        typer.Option("--authorized", help="Confirm you are allowed to audit this code."),
    ] = False,
    config: ConfigOption = None,
    output_format: Annotated[
        OutputFormat, typer.Option("--format", "-f", help="Output format.")
    ] = OutputFormat.TEXT,
) -> None:
    """Map routes, guards and data access. Nothing is executed and no scanner runs."""
    dirs = resolve_app_dirs()
    loaded = load_user_config(config, dirs)
    root = validate_root(path)
    _confirm_authorization(root, authorized)
    ensure_private_dir(dirs.data_dir)
    ensure_private_dir(dirs.data_dir / "scans")
    snapshot = Path(tempfile.mkdtemp(prefix="routes-", dir=dirs.data_dir / "scans"))
    try:
        manifest = build_manifest(root, loaded.config.scope, copy_to=snapshot)
        context = build_context(snapshot, manifest)
    finally:
        shutil.rmtree(snapshot, ignore_errors=True)
    if output_format is OutputFormat.JSON:
        sys.stdout.write(context.model_dump_json(indent=2) + "\n")
    else:
        render_routes(out, context, only_unguarded=unguarded)


@app.command()
def dashboard(
    port: Annotated[
        int, typer.Option("--port", "-p", min=0, max=65535, help="Port on 127.0.0.1 (0: any).")
    ] = 0,
    no_browser: Annotated[
        bool, typer.Option("--no-browser", help="Print the address instead of opening it.")
    ] = False,
) -> None:
    """Open the local dashboard: audits, findings, attack surface, chat and models."""
    from d3argus.api.server import serve  # imported lazily: the CLI starts faster without it

    dirs = resolve_app_dirs()
    ensure_private_dir(dirs.data_dir)

    def announce(url: str) -> None:
        err.print(Text("d3argus dashboard", style="bold"))
        err.print(Text("Open this address (it contains this session's access token):"))
        err.print(Text(f"  {url}", style="cyan"))
        err.print(Text("Listening on 127.0.0.1 only. Press Ctrl+C to stop.", style="dim"))

    try:
        serve(dirs, port=port, open_browser=not no_browser, announce=announce)
    except OSError as exc:
        raise ConfigError(f"could not listen on 127.0.0.1:{port}: {exc.strerror}") from None


@app.command(name="app")
def desktop_app(
    page: Annotated[
        str | None,
        typer.Option(
            "--page", help="Page to open: command, overview, audits, findings, chat, models…"
        ),
    ] = None,
) -> None:
    """Open d3argus as a desktop application, in its own window."""
    from d3argus.desktop import PAGES, run_app  # imported lazily: needs the desktop extra

    if page is not None and page not in PAGES:
        raise ConfigError(f"unknown page {page!r}; choose one of {', '.join(PAGES)}")
    dirs = resolve_app_dirs()
    ensure_private_dir(dirs.data_dir)
    try:
        run_app(dirs, page=page)
    except OSError as exc:
        raise ConfigError(f"could not start the local server: {exc}") from None


_VERDICT_EXIT = {
    Verdict.BLOCKED: ExitCode.BLOCKING_FINDINGS,
    Verdict.INSUFFICIENT_COVERAGE: ExitCode.INCOMPLETE,
    Verdict.REVIEW_REQUIRED: ExitCode.OK,
    Verdict.CONDITIONAL_PASS: ExitCode.OK,
}


def _audit(
    root: Path,
    loaded: LoadedConfig,
    dirs: AppDirs,
    update_advisories: bool,
    history: bool,
    report_target: Path | None,
    output_format: "OutputFormat",
) -> None:
    def progress(stage: str, detail: str, /, **facts: Any) -> None:
        if facts.get("phase") == "start":
            return
        err.print(Text(f"  {stage:<14}", style="dim") + Text(safe_text(detail), style="dim"))

    err.print(Text(f"Auditing {safe_text(str(root))}", style="bold"))
    report = run_audit(
        root,
        loaded.config,
        dirs,
        options=AuditOptions(update_advisories=update_advisories, scan_history=history),
        progress=progress,
    )
    document = report.model_dump_json(indent=2)
    if report_target is not None:
        _write_private(report_target, document + "\n", overwrite=True)
    if output_format is OutputFormat.JSON:
        sys.stdout.write(document + "\n")
    else:
        render_report(out, report)
    code = _VERDICT_EXIT[report.gate.verdict]
    if code is not ExitCode.OK:
        raise typer.Exit(code)


def _storage(dirs: AppDirs) -> Storage:
    database = dirs.data_dir / "d3argus.db"
    if not database.exists():
        raise ConfigError("no audits yet; run d3argus scan first")
    return Storage.open(database)


@app.command()
def status(
    limit: Annotated[int, typer.Option("--limit", "-n", min=1, max=500)] = 20,
) -> None:
    """List recent audits."""
    storage = _storage(resolve_app_dirs())
    try:
        render_scans(out, storage.list_scans(limit))
    finally:
        storage.close()


@app.command()
def findings(
    scan_id: Annotated[str, typer.Argument(help="Audit id or unique prefix.")],
    output_format: Annotated[
        OutputFormat, typer.Option("--format", "-f", help="Output format.")
    ] = OutputFormat.TEXT,
    show_rejected: Annotated[
        bool, typer.Option("--all", help="Include rejected findings.")
    ] = False,
) -> None:
    """Show the findings of an audit."""
    storage = _storage(resolve_app_dirs())
    try:
        items = storage.findings(storage.resolve(scan_id))
    finally:
        storage.close()
    if not show_rejected:
        items = [f for f in items if f.verification_status.value != "rejected"]
    if output_format is OutputFormat.JSON:
        sys.stdout.write(
            "[" + ",".join(f.model_dump_json() for f in items) + "]\n",
        )
    else:
        render_findings(out, items)


@app.command()
def report(
    scan_id: Annotated[str, typer.Argument(help="Audit id or unique prefix.")],
    output: Annotated[
        Path | None, typer.Option("--output", "-o", help="Write to this file instead of stdout.")
    ] = None,
) -> None:
    """Export the full JSON report of an audit."""
    storage = _storage(resolve_app_dirs())
    try:
        document = storage.report(storage.resolve(scan_id))
    finally:
        storage.close()
    if document is None:
        raise ConfigError("this audit did not finish, so it has no report")
    text = json.dumps(document, indent=2) + "\n"
    if output is None:
        sys.stdout.write(text)
    else:
        _write_private(output.expanduser().resolve(), text, overwrite=True)
        out.print(Text(f"Report written to {safe_text(str(output))}"))


@app.command()
def purge(
    scan_id: Annotated[str | None, typer.Argument(help="Audit id or unique prefix.")] = None,
    purge_all: Annotated[bool, typer.Option("--all", help="Delete every stored audit.")] = False,
) -> None:
    """Delete stored audits: findings, reports and any kept snapshot."""
    if (scan_id is None) == (not purge_all):
        raise ConfigError("pass an audit id or --all")
    dirs = resolve_app_dirs()
    storage = _storage(dirs)
    try:
        ids = (
            [r.id for r in storage.list_scans(100_000)]
            if purge_all
            else [storage.resolve(scan_id or "")]
        )
        for sid in ids:
            storage.delete_scan(sid)
            shutil.rmtree(dirs.data_dir / "scans" / sid, ignore_errors=True)
    finally:
        storage.close()
    out.print(f"Deleted {len(ids)} audit(s).")


# --- entry point ---------------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    """Run the CLI and map every outcome to a documented exit code."""
    try:
        result = app(args=argv, prog_name="d3argus", standalone_mode=False)
    except typer.TyperException as exc:  # usage errors: unknown option, missing argument, ...
        show = getattr(exc, "show", None)
        if callable(show):
            show()
        else:  # pragma: no cover - every current subclass implements show()
            err.print(Text(f"error: {safe_text(exc.format_message())}", style="red"))
        return ExitCode.CONFIG_ERROR
    except typer.Abort:
        err.print("Interrupted.")
        return ExitCode.INTERRUPTED
    except D3argusError as exc:
        err.print(Text(f"error: {safe_text(str(exc))}", style="red"))
        return exc.exit_code
    except KeyboardInterrupt:
        err.print("Interrupted.")
        return ExitCode.INTERRUPTED
    except Exception as exc:  # last-resort mapping to a documented exit code
        if os.environ.get("D3ARGUS_DEBUG") == "1":
            raise
        err.print(
            Text(
                f"internal error: {type(exc).__name__}. Re-run with D3ARGUS_DEBUG=1 for details.",
                style="red",
            ),
        )
        return ExitCode.EXECUTION_ERROR
    return result if isinstance(result, int) else ExitCode.OK
