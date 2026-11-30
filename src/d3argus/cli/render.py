"""Terminal rendering. Every string that did not originate in d3argus goes through safe_text."""

from collections import defaultdict
from typing import TYPE_CHECKING

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from d3argus.text import safe_text
from d3argus.workspace.manifest import (
    REASON_LABELS,
    Exclusion,
    ExclusionReason,
    SnapshotManifest,
)

if TYPE_CHECKING:
    from d3argus.context.model import ApplicationContext, Route
    from d3argus.reporting.model import AuditReport
    from d3argus.schemas.finding import Finding
    from d3argus.storage.db import ScanRecord

MAX_EXAMPLES = 3
MAX_GAPS_LISTED = 20


def make_console(*, stderr: bool = False) -> Console:
    # markup and emoji are disabled so that untrusted text can never be interpreted as styling.
    return Console(stderr=stderr, markup=False, emoji=False, highlight=False, soft_wrap=True)


def human_bytes(size: int) -> str:
    value = float(size)
    for unit in ("B", "KiB", "MiB", "GiB"):
        if value < 1024 or unit == "GiB":
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    raise AssertionError("unreachable")  # pragma: no cover


def _field(label: str, value: str | Text) -> Text:
    line = Text()
    line.append(f"{label:<13}", style="bold")
    line.append(value if isinstance(value, Text) else Text(value))
    return line


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    word = singular if count == 1 else (plural or f"{singular}s")
    return f"{count:,} {word}"


def _revision_text(manifest: SnapshotManifest) -> str:
    revision = manifest.revision
    if revision.vcs == "none":
        return "not a git repository"
    parts = ["git"]
    if revision.ref:
        parts.append(safe_text(revision.ref.removeprefix("refs/heads/")))
    if revision.commit:
        parts.append(f"@ {revision.commit[:12]}")
    text = " ".join(parts)
    return f"{text} ({revision.note})" if revision.note else text


def _repo_config_text(manifest: SnapshotManifest) -> str:
    status = manifest.repo_config
    if not status.found:
        return "none"
    if status.error:
        return f".d3argus.yml found, {safe_text(status.error)}"
    if status.applied:
        return f".d3argus.yml applied ({_plural(len(status.excludes), 'exclude pattern')})"
    return (
        f".d3argus.yml found, not applied ({_plural(len(status.excludes), 'exclude pattern')}; "
        "set scope.trust_repository_config to apply)"
    )


def _group(exclusions: list[Exclusion]) -> dict[str, list[Exclusion]]:
    groups: dict[str, list[Exclusion]] = defaultdict(list)
    for exclusion in exclusions:
        groups[REASON_LABELS[exclusion.reason]].append(exclusion)
    return groups


def render_manifest(console: Console, manifest: SnapshotManifest) -> None:
    manifests = sum(1 for f in manifest.files if f.manifest)
    gaps = manifest.coverage_gaps
    excluded_total = len(manifest.exclusions) + manifest.exclusions_omitted

    console.print(Text("d3argus dry run · nothing was copied, stored or sent", style="bold"))
    console.print()
    console.print(_field("Root", safe_text(manifest.root)))
    console.print(_field("Revision", _revision_text(manifest)))
    console.print(
        _field(
            "Included",
            f"{_plural(len(manifest.files), 'file')} · {human_bytes(manifest.bytes_included)} · "
            f"{_plural(manifests, 'manifest or lockfile', 'manifests and lockfiles')}",
        ),
    )
    gap_note = f" ({_plural(len(gaps), 'coverage gap')})" if gaps else ""
    console.print(_field("Excluded", f"{_plural(excluded_total, 'entry', 'entries')}{gap_note}"))
    console.print(_field("Repo config", _repo_config_text(manifest)))
    console.print(_field("Content hash", f"sha256:{manifest.content_sha256}"))

    if manifest.exclusions:
        console.print()
        table = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False, header_style="bold")
        table.add_column("Excluded because")
        table.add_column("Count", justify="right")
        table.add_column("Examples", overflow="fold")
        for label, items in sorted(_group(manifest.exclusions).items(), key=lambda kv: -len(kv[1])):
            examples = ", ".join(safe_text(e.path) for e in items[:MAX_EXAMPLES])
            if len(items) > MAX_EXAMPLES:
                examples += ", …"
            table.add_row(Text(label), Text(str(len(items))), Text(examples))
        console.print(table)

    escaping = [
        e
        for e in manifest.exclusions
        if e.reason is ExclusionReason.SYMLINK and e.detail and "outside the root" in e.detail
    ]
    if escaping:
        console.print()
        console.print(
            Text("Symbolic links pointing outside the audit root (not followed):", style="bold"),
        )
        for link in escaping[:MAX_GAPS_LISTED]:
            console.print(Text(f"  {safe_text(link.path)}"))

    if gaps:
        console.print()
        console.print(Text("Not analyzed (coverage gaps):", style="bold yellow"))
        for gap in gaps[:MAX_GAPS_LISTED]:
            detail = f" ({safe_text(gap.detail)})" if gap.detail else ""
            console.print(Text(f"  {safe_text(gap.path)}: {REASON_LABELS[gap.reason]}{detail}"))
        if len(gaps) > MAX_GAPS_LISTED:
            console.print(Text(f"  … and {len(gaps) - MAX_GAPS_LISTED} more"))

    if manifest.truncated:
        console.print()
        console.print(
            Text(
                "Limits reached: the walk stopped early and the manifest is incomplete. "
                "Raise scope.max_files or scope.max_total_bytes, or exclude more paths.",
                style="bold red",
            ),
        )


# --- audits ----------------------------------------------------------------------------------

_SEVERITY_STYLE = {
    "critical": "bold red",
    "high": "red",
    "medium": "yellow",
    "low": "cyan",
    "info": "dim",
}
_STATUS_STYLE = {
    "confirmed": "bold",
    "probable": "",
    "needs_review": "yellow",
    "rejected": "dim strike",
    "not_applicable": "dim",
}
_VERDICT_STYLE = {
    "blocked": "bold white on red",
    "insufficient_coverage": "bold black on yellow",
    "review_required": "bold black on yellow",
    "conditional_pass": "bold black on green",
}
_TOOL_STYLE = {"ok": "green", "missing": "yellow", "skipped": "dim"}
_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}


def _location(finding: "Finding") -> str:
    if finding.locations:
        loc = finding.locations[0]
        return f"{safe_text(loc.path)}:{loc.start_line}"
    for item in finding.evidence:
        path = getattr(item, "path", None) or getattr(item, "manifest_path", None)
        if path:
            return safe_text(str(path))
    return "-"


def render_findings(console: Console, findings: list["Finding"]) -> None:
    if not findings:
        console.print(Text("No findings.", style="green"))
        return
    table = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False, header_style="bold")
    table.add_column("Severity")
    table.add_column("Status")
    table.add_column("Finding", overflow="fold", ratio=3)
    table.add_column("Location", overflow="fold", ratio=2)
    ordered = sorted(findings, key=lambda f: (_RANK[f.severity.value], f.title))
    for finding in ordered:
        table.add_row(
            Text(finding.severity.value, style=_SEVERITY_STYLE[finding.severity.value]),
            Text("accepted risk", style="dim")
            if finding.lifecycle_status.value == "accepted_risk"
            else Text(
                finding.verification_status.value.replace("_", " "),
                style=_STATUS_STYLE[finding.verification_status.value],
            ),
            Text(safe_text(finding.title)),
            Text(_location(finding)),
        )
    console.print(table)


def render_report(console: Console, report: "AuditReport") -> None:
    console.print()
    console.print(_field("Root", safe_text(report.root)))
    rev = report.revision
    if rev.vcs == "git" and rev.commit:
        ref = safe_text((rev.ref or "").removeprefix("refs/heads/"))
        console.print(_field("Revision", f"git {ref} @ {rev.commit[:12]}".replace("  ", " ")))
    console.print(
        _field(
            "Snapshot",
            f"{_plural(report.manifest.files, 'file')} · {human_bytes(report.manifest.bytes)} · "
            f"sha256:{report.manifest.content_sha256[:16]}…",
        ),
    )
    tools = Text()
    for i, run in enumerate(report.tools):
        if i:
            tools.append("  ")
        style = _TOOL_STYLE.get(run.status.value, "red")
        tools.append(run.name, style="bold")
        label = run.status.value if run.status.value != "ok" else f"{run.findings}"
        tools.append(f" {label}", style=style)
    console.print(_field("Scanners", tools))
    console.print(_field("History", safe_text(report.history_note)))
    if report.context is not None:
        console.print(_field("Routes", _surface(report.context)))

    active = report.active_findings
    console.print()
    render_findings(console, active)
    rejected = len(report.findings) - len(active)
    if rejected:
        console.print(
            Text(
                f"{_plural(rejected, 'finding')} rejected during verification (see --all).",
                style="dim",
            )
        )

    changes = report.changes
    if changes.previous_scan is not None:
        console.print(
            Text(
                f"Since the previous audit: {changes.new} new · {changes.recurring} recurring · "
                f"{changes.resolved} resolved",
                style="dim",
            ),
        )
    for run in report.tools:
        if run.status.value not in ("ok",) and run.detail:
            console.print(Text(f"{run.name}: {safe_text(run.detail)}", style="yellow"))
        for note in run.notes:
            console.print(Text(f"{run.name}: {safe_text(note)}", style="dim"))

    console.print()
    verdict = report.gate.verdict.value
    line = Text(f" {verdict.replace('_', ' ').upper()} ", style=_VERDICT_STYLE[verdict])
    line.append("  " + safe_text("; ".join(report.gate.reasons)))
    console.print(line)
    console.print(
        Text(f"Audit {report.scan_id}  ·  d3argus findings {str(report.scan_id)[:8]}", style="dim")
    )


def _surface(context: "ApplicationContext") -> Text:
    public = sum(1 for r in context.routes if not r.guarded and "public-by-design" in r.tags)
    unguarded = sum(1 for r in context.routes if not r.guarded) - public
    line = Text(_plural(len(context.routes), "route"))
    if context.routes:
        line.append(" · ")
        line.append(f"{unguarded:,} without a guard", style="yellow" if unguarded else "green")
        if public:
            line.append(f" · {public:,} public by design")
    frameworks = ", ".join(safe_text(f.name) for f in context.frameworks)
    if frameworks:
        line.append(f" · {frameworks}", style="dim")
    return line


_METHOD_STYLE = {"GET": "cyan", "DELETE": "red", "ANY": "magenta"}


def _route_label(route: "Route") -> Text:
    if route.framework == "nextjs-action":
        label = Text("action ", style="dim")
        label.append(safe_text(route.handler.symbol or route.path))
    else:
        label = Text(safe_text(route.path))
    interesting = [t for t in route.tags if t in ("admin", "payments", "webhook", "destructive")]
    if interesting:
        label.append("  " + " ".join(interesting), style="dim")
    return label


def _guard_text(route: "Route") -> Text:
    if "webhook" in route.tags and not route.guards:
        if route.signature_check is not None:
            return Text("signature check", style="green")
        return Text("no signature check", style="yellow")
    if not route.guards:
        public = "public-by-design" in route.tags
        return Text("public" if public else "none found", style="dim" if public else "yellow")
    names = [safe_text(g.name.rsplit("/", 1)[-1]) for g in route.guards[:2]]
    more = len(route.guards) - len(names)
    return Text(", ".join(names) + (f" +{more}" if more else ""), style="green")


def _access_text(route: "Route") -> Text:
    if not route.data_access:
        return Text("-", style="dim")
    first = route.data_access[0]
    label = f"{first.model}.{first.operation}" if first.model else first.operation
    if first.kind == "raw_sql":
        label = f"raw SQL ({first.operation})"
    more = len(route.data_access) - 1
    return Text(safe_text(label) + (f" +{more}" if more else ""))


def render_routes(console: Console, context: "ApplicationContext", *, only_unguarded: bool) -> None:
    routes = [r for r in context.routes if not (only_unguarded and r.guarded)]
    if not context.frameworks:
        console.print(Text("No supported web framework was detected.", style="yellow"))
    if routes:
        table = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False, header_style="bold")
        table.add_column("Method")
        table.add_column("Route", overflow="fold", ratio=4)
        table.add_column("Guard", overflow="fold", ratio=2)
        table.add_column("Data access", overflow="fold", ratio=2)
        table.add_column("Handler", overflow="fold", ratio=3)
        for route in routes:
            table.add_row(
                Text(route.method, style=_METHOD_STYLE.get(route.method, "bold")),
                _route_label(route),
                _guard_text(route),
                _access_text(route),
                Text(f"{safe_text(route.handler.path)}:{route.handler.line}", style="dim"),
            )
        console.print(table)
    console.print(_surface(context))
    for error in context.parse_errors[:5]:
        console.print(Text(safe_text(error), style="yellow"))
    console.print(
        Text(
            "Found by parsing: a guard was found, not proven correct; "
            '"none found" may hide a check the parser did not follow.',
            style="dim",
        ),
    )


def render_scans(console: Console, scans: list["ScanRecord"]) -> None:
    if not scans:
        console.print("No audits yet.")
        return
    table = Table(box=box.SIMPLE_HEAD, show_edge=False, pad_edge=False, header_style="bold")
    for column in ("Audit", "Started", "State", "Verdict", "Findings", "Root"):
        table.add_column(column, overflow="fold")
    for scan in scans:
        verdict = scan.verdict or "-"
        table.add_row(
            scan.id[:8],
            scan.created_at.astimezone().strftime("%Y-%m-%d %H:%M"),
            scan.state.value,
            Text(verdict.replace("_", " "), style=_VERDICT_STYLE.get(verdict, "")),
            str(scan.finding_count),
            Text(safe_text(scan.root)),
        )
    console.print(table)
