"""Run a deterministic audit end to end.

The stages follow the lifecycle in engine/lifecycle.py. Each transition is persisted before the
stage runs. Whatever happens, the private snapshot and history clone are deleted at the end unless
the user asked to keep snapshots.
"""

import shutil
import time
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID, uuid4

from d3argus import __version__
from d3argus.appdirs import AppDirs, ensure_private_dir
from d3argus.config.models import AcceptedRisk, UserConfig
from d3argus.context.builder import build_context
from d3argus.context.checks import context_findings
from d3argus.context.model import ApplicationContext
from d3argus.engine.lifecycle import AuditState
from d3argus.policy.release_gate import evaluate
from d3argus.redaction.secrets import Redactor, SecretFingerprinter
from d3argus.reporting.model import AuditReport, Changes, Inventory, ManifestSummary
from d3argus.scanners.base import Adapter, AdapterResult, ScanContext, ToolRun, ToolStatus
from d3argus.scanners.registry import ADAPTERS, locate
from d3argus.schemas.finding import (
    Finding,
    LifecycleStatus,
    RepositoryRevision,
    RiskAcceptance,
    ScannerSource,
    Sighting,
)
from d3argus.storage.db import Storage
from d3argus.verification.evidence import deduplicate, validate_evidence
from d3argus.workspace.globs import Glob
from d3argus.workspace.history import sanitized_clone
from d3argus.workspace.manifest import SnapshotManifest
from d3argus.workspace.walker import build_manifest


class Progress(Protocol):
    """Receives one line per audit step for people (``detail``) and, for interfaces that show the
    audit live, structured facts: ``phase`` is ``start`` or ``end``, and an ``end`` may carry
    counts, durations and the first few routes or findings found. Facts never include evidence or
    file contents; findings carry only severity, title and path."""

    def __call__(self, stage: str, detail: str, /, **facts: Any) -> None: ...


def _quiet(stage: str, detail: str, /, **facts: Any) -> None:
    return None


SAMPLE = 8
"""Findings per step shown while an audit runs (the report has them all)."""


def _sample(findings: list[Finding]) -> list[dict[str, str]]:
    ranked = sorted(findings, key=lambda f: _SEVERITY_RANK.get(f.severity.value, 9))
    return [
        {
            "severity": f.severity.value,
            "title": f.title[:160],
            "path": f.locations[0].path[:200] if f.locations else "",
        }
        for f in ranked[:SAMPLE]
    ]


_SEVERITY_RANK = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
Locator = Callable[[Adapter], tuple[str, str] | None]

_LANGUAGES = {
    ".py": "python",
    ".js": "javascript",
    ".jsx": "javascript",
    ".mjs": "javascript",
    ".cjs": "javascript",
    ".ts": "typescript",
    ".tsx": "typescript",
    ".sql": "sql",
    ".prisma": "prisma",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".sh": "shell",
    ".go": "go",
    ".rb": "ruby",
    ".java": "java",
    ".php": "php",
}

LIMITATIONS = [
    "Static analysis only: nothing was executed and no running service was contacted.",
    "Findings come from deterministic scanners and the context engine; AI review is not part of "
    "this audit profile.",
    "Context findings are hypotheses based on a control that was not found; each needs a human "
    "review before it is treated as a vulnerability.",
    "Dependency findings mean an affected version is present, not that the vulnerable code is "
    "reachable.",
    "Configuration in the repository may differ from what is deployed.",
    "An audit with no findings is not proof that the application is secure.",
]


@dataclass(frozen=True)
class AuditOptions:
    update_advisories: bool = False
    scan_history: bool | None = None


def _inventory(manifest: SnapshotManifest) -> Inventory:
    languages: Counter[str] = Counter()
    for entry in manifest.files:
        suffix = Path(entry.path).suffix.lower()
        if suffix in _LANGUAGES:
            languages[_LANGUAGES[suffix]] += 1
    return Inventory(
        languages=dict(languages.most_common()),
        manifests=[f.path for f in manifest.files if f.manifest],
    )


def _revision(manifest: SnapshotManifest) -> RepositoryRevision:
    rev = manifest.revision
    return RepositoryRevision(
        vcs=rev.vcs,
        commit=rev.commit,
        ref=rev.ref,
        dirty=rev.dirty,
        manifest_sha256=manifest.content_sha256,
    )


def _with_history(findings: list[Finding], earlier: Mapping[str, str]) -> list[Finding]:
    tracked = []
    for finding in findings:
        if finding.fingerprint in earlier:
            first = Sighting.model_validate_json(earlier[finding.fingerprint])
            finding = finding.model_copy(
                update={"first_seen": first, "lifecycle_status": LifecycleStatus.OPEN},
            )
        tracked.append(finding)
    return tracked


def _accept(
    findings: list[Finding], accepted: list[AcceptedRisk], now: datetime, source: str
) -> list[Finding]:
    """Mark findings covered by a current acceptance. They stay in the report, visibly."""
    if not accepted:
        return findings
    current = [(a, Glob.compile(a.path)) for a in accepted if a.expires >= now.date()]
    result = []
    for finding in findings:
        rules = {s.rule for s in finding.sources if isinstance(s, ScannerSource)}
        paths = {loc.path for loc in finding.locations}
        match = next(
            (
                a
                for a, glob in current
                if a.rule in rules and any(glob.matches_file(p) for p in paths)
            ),
            None,
        )
        if match is not None:
            finding = finding.model_copy(
                update={
                    "lifecycle_status": LifecycleStatus.ACCEPTED_RISK,
                    "risk_acceptance": RiskAcceptance(
                        reason=match.reason,
                        accepted_by=source,
                        accepted_at=now,
                        scope=f"rule {match.rule} in {match.path}",
                        expires_at=datetime.combine(match.expires, datetime.max.time(), UTC),
                    ),
                },
            )
        result.append(finding)
    return result


def run_audit(
    root: Path,
    config: UserConfig,
    dirs: AppDirs,
    *,
    options: AuditOptions = AuditOptions(),
    progress: Progress = _quiet,
    adapters: Mapping[str, Adapter] | None = None,
    locator: Locator | None = None,
) -> AuditReport:
    ensure_private_dir(dirs.data_dir)
    storage = Storage.open(dirs.data_dir / "d3argus.db")
    scan_id = uuid4()
    sid = str(scan_id)
    started = datetime.now(UTC)
    workdir = dirs.data_dir / "scans" / sid
    snapshot = workdir / "snapshot"
    storage.create_scan(sid, str(root))
    try:
        ensure_private_dir(workdir)
        snapshot.mkdir(mode=0o700)
        storage.transition(sid, AuditState.SNAPSHOT)
        progress("snapshot", "copying files read-only", phase="start")
        step = time.monotonic()
        manifest = build_manifest(root, config.scope, copy_to=snapshot)
        progress(
            "snapshot",
            f"{len(manifest.files):,} files",
            phase="end",
            status="ok",
            files=len(manifest.files),
            bytes=manifest.bytes_included,
            excluded=len(manifest.exclusions) + manifest.exclusions_omitted,
            duration_ms=_ms(step),
        )

        storage.transition(sid, AuditState.INVENTORY)
        progress("inventory", "detecting languages and manifests", phase="start")
        step = time.monotonic()
        inventory = _inventory(manifest)
        progress(
            "inventory",
            ", ".join(inventory.languages) or "no recognized languages",
            phase="end",
            status="ok",
            languages=dict(inventory.languages),
            duration_ms=_ms(step),
        )

        storage.transition(sid, AuditState.CONTEXT_BUILDING)
        ctx = ScanContext(
            scan_id=scan_id,
            tree=snapshot,
            workdir=workdir / "tools",
            manifest=manifest,
            revision=_revision(manifest),
            timeout=float(config.scanners.timeout_seconds),
            fingerprinter=SecretFingerprinter.load_or_create(dirs.data_dir),
            redactor=Redactor(),
            advisory_cache=dirs.cache_dir / "advisories",
            update_advisories=options.update_advisories or config.scanners.update_advisories,
            now=started,
        )
        context, context_run, context_raw = _build_context(ctx, progress)

        storage.transition(sid, AuditState.STATIC_ANALYSIS)
        scan_history = (
            config.scanners.scan_history if options.scan_history is None else options.scan_history
        )
        if scan_history:
            progress("history", "cloning history without hooks or filters", phase="start")
        step = time.monotonic()
        history = (
            sanitized_clone(root, workdir / "history.git", timeout=config.scanners.timeout_seconds)
            if scan_history
            else None
        )
        history_note = history.note if history else "history scanning disabled"
        if scan_history:
            progress(
                "history",
                history_note,
                phase="end",
                status="ok" if history and history.path else "skipped",
                duration_ms=_ms(step),
            )
        ctx.history_clone = history.path if history else None
        tool_runs, raw = _run_scanners(
            ctx, config, adapters or ADAPTERS, locator or locate, progress
        )
        tool_runs = [context_run, *tool_runs]
        raw = [*context_raw, *raw]

        storage.transition(sid, AuditState.VERIFICATION)
        progress("verification", f"checking evidence for {len(raw)} result(s)", phase="start")
        step = time.monotonic()
        files = {f.path for f in manifest.files}
        validated = [validate_evidence(f, snapshot, files, started) for f in raw]
        unique, _ = deduplicate(validated)
        rejected = sum(1 for f in validated if f.verification_status.value == "rejected")
        progress(
            "verification",
            f"{len(unique)} unique finding(s), {len(raw) - len(unique)} duplicate(s)",
            phase="end",
            status="ok",
            results=len(raw),
            unique=len(unique),
            rejected=rejected,
            duration_ms=_ms(step),
        )
        previous = storage.previous_scan(str(root), sid)
        findings = _with_history(unique, storage.first_seen_by_fingerprint(str(root), sid))
        findings = _accept(findings, config.policy.accepted, started, "user configuration")
        previous_prints = storage.fingerprints(previous) if previous else set()
        current_prints = {f.fingerprint for f in findings}
        changes = Changes(
            previous_scan=UUID(previous) if previous else None,
            new=len(current_prints - previous_prints) if previous else len(current_prints),
            recurring=len(current_prints & previous_prints),
            resolved=len(previous_prints - current_prints),
        )

        storage.transition(sid, AuditState.RISK_ASSESSMENT)
        gaps = _coverage_gaps(manifest, tool_runs)
        gate = evaluate(
            findings,
            gaps,
            block_threshold=config.policy.block_threshold,
            review_threshold=config.policy.review_threshold,
        )
        progress(
            "gate",
            gate.verdict.value.replace("_", " "),
            phase="end",
            status="ok",
            verdict=gate.verdict.value,
            new=changes.new,
            recurring=changes.recurring,
            resolved=changes.resolved,
        )

        storage.transition(sid, AuditState.REPORTING)
        final = AuditState.PARTIAL if gaps else AuditState.COMPLETED
        report = AuditReport(
            tool_version=__version__,
            scan_id=scan_id,
            started_at=started,
            finished_at=datetime.now(UTC),
            root=str(root),
            state=final.value,
            revision=ctx.revision,
            manifest=ManifestSummary(
                files=len(manifest.files),
                bytes=manifest.bytes_included,
                exclusions=len(manifest.exclusions) + manifest.exclusions_omitted,
                coverage_gaps=len(manifest.coverage_gaps),
                truncated=manifest.truncated,
                content_sha256=manifest.content_sha256,
            ),
            inventory=inventory,
            tools=tool_runs,
            history_note=history_note,
            coverage_gaps=gaps,
            gate=gate,
            changes=changes,
            context=context,
            findings=findings,
            limitations=LIMITATIONS,
        )
        storage.save_findings(sid, findings)
        storage.finish(
            sid,
            verdict=gate.verdict.value,
            commit_id=manifest.revision.commit,
            content_sha256=manifest.content_sha256,
            report=report.model_dump(mode="json"),
        )
        storage.transition(sid, final)
    except KeyboardInterrupt:
        storage.transition(sid, AuditState.CANCELLED, "interrupted by the user")
        raise
    except BaseException as exc:
        storage.transition(sid, AuditState.FAILED, type(exc).__name__)
        raise
    else:
        return report
    finally:
        storage.close()
        shutil.rmtree(workdir / "tools", ignore_errors=True)
        shutil.rmtree(workdir / "history.git", ignore_errors=True)
        shutil.rmtree(workdir / "git-work", ignore_errors=True)
        if not config.retention.keep_snapshots:
            shutil.rmtree(snapshot, ignore_errors=True)


def _build_context(
    ctx: ScanContext, progress: Progress
) -> tuple[ApplicationContext | None, ToolRun, list[Finding]]:
    started = time.monotonic()
    progress("context", "parsing routes, guards and data access", phase="start")
    try:
        context = build_context(ctx.tree, ctx.manifest)
        findings = context_findings(context, ctx)
    except Exception as exc:  # noqa: BLE001 - a parser bug must not stop the scanners
        progress("context", "failed", phase="end", status="failed", duration_ms=_ms(started))
        return (
            None,
            ToolRun(
                name="context",
                required=False,
                status=ToolStatus.FAILED,
                version=__version__,
                duration_ms=int((time.monotonic() - started) * 1000),
                detail=f"context engine error: {type(exc).__name__}",
            ),
            [],
        )
    frameworks = ", ".join(f.name for f in context.frameworks) or "no supported framework"
    unguarded = sum(1 for r in context.routes if not r.guarded and "public-by-design" not in r.tags)
    progress(
        "context",
        f"{frameworks}; {len(context.routes)} route(s), {unguarded} without a guard",
        phase="end",
        status="ok",
        frameworks=[f.name for f in context.frameworks],
        files_parsed=context.files_parsed,
        routes=len(context.routes),
        unguarded=unguarded,
        route_sample=[
            {"method": r.method, "path": r.path[:200], "guarded": r.guarded}
            for r in context.routes[:60]
        ],
        findings=len(findings),
        found=_sample(findings),
        duration_ms=_ms(started),
    )
    return (
        context,
        ToolRun(
            name="context",
            required=False,
            status=ToolStatus.OK,
            version=__version__,
            duration_ms=int((time.monotonic() - started) * 1000),
            findings=len(findings),
            notes=[f"{len(context.parse_errors)} file(s) parsed with errors"]
            if context.parse_errors
            else [],
        ),
        findings,
    )


def _run_scanners(
    ctx: ScanContext,
    config: UserConfig,
    adapters: Mapping[str, Adapter],
    locator: Locator,
    progress: Progress,
) -> tuple[list[ToolRun], list[Finding]]:
    runs: list[ToolRun] = []
    findings: list[Finding] = []
    for name in config.scanners.enabled:
        adapter = adapters.get(name)
        required = name in config.scanners.required
        if adapter is None:
            runs.append(
                ToolRun(
                    name=name,
                    required=required,
                    status=ToolStatus.SKIPPED,
                    detail="no adapter available",
                )
            )
            continue
        found = locator(adapter)
        if found is None:
            runs.append(
                ToolRun(
                    name=name,
                    required=required,
                    status=ToolStatus.MISSING,
                    detail=f"not installed ({' or '.join(adapter.executables)})",
                )
            )
            progress(name, "not installed", phase="end", status="missing")
            continue
        executable, version = found
        progress(name, f"running {Path(executable).name} {version or ''}".strip(), phase="start")
        ctx.workdir.mkdir(mode=0o700, parents=True, exist_ok=True)
        try:
            result = adapter.scan(ctx, executable, version)
        except Exception as exc:  # noqa: BLE001 - one adapter's bug must not hide the others
            result = AdapterResult(ToolStatus.FAILED, detail=f"adapter error: {type(exc).__name__}")
        findings.extend(result.findings)
        runs.append(
            ToolRun(
                name=name,
                required=required,
                status=result.status,
                executable=executable,
                version=version,
                duration_ms=result.duration_ms,
                findings=len(result.findings),
                detail=result.detail,
                notes=result.notes,
            ),
        )
        progress(
            name,
            f"{result.status.value}, {len(result.findings)} finding(s)",
            phase="end",
            status=result.status.value,
            version=version,
            findings=len(result.findings),
            found=_sample(result.findings),
            duration_ms=result.duration_ms,
        )
    return runs, findings


def _ms(since: float) -> int:
    return int((time.monotonic() - since) * 1000)


def _coverage_gaps(manifest: SnapshotManifest, runs: list[ToolRun]) -> list[str]:
    gaps = [
        f"required scanner {run.name} did not complete ({run.status.value}"
        + (f": {run.detail}" if run.detail else "")
        + ")"
        for run in runs
        if run.required and run.status is not ToolStatus.OK
    ]
    if manifest.truncated:
        gaps.append("scope limits were reached; not every file was analyzed")
    return gaps
