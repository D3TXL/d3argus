"""Terminal rendering. Every string that did not originate in d3argus goes through safe_text."""

from collections import defaultdict

from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text

from d3argus.text import safe_text
from d3argus.workspace.manifest import REASON_LABELS, Exclusion, SnapshotManifest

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
    line = Text(f"{label:<13}", style="bold")
    line.append(value if isinstance(value, Text) else Text(value))
    return line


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
        return f".d3argus.yml applied ({len(status.excludes)} exclude patterns)"
    return (
        f".d3argus.yml found, not applied ({len(status.excludes)} exclude patterns; "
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
            f"{len(manifest.files):,} files · {human_bytes(manifest.bytes_included)} · "
            f"{manifests} manifests and lockfiles",
        ),
    )
    gap_note = f" ({len(gaps)} coverage gaps)" if gaps else ""
    console.print(_field("Excluded", f"{excluded_total:,} entries{gap_note}"))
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
