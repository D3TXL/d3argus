"""Known-vulnerable dependencies from lockfiles, matched against a local OSV database."""

from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from types import MappingProxyType
from typing import Any

from d3argus.scanners.base import (
    AdapterResult,
    ScanContext,
    ToolStatus,
    fingerprint,
    make_finding,
    parse_json,
)
from d3argus.scanners.common import parse_error, run_failure
from d3argus.scanners.runner import run_tool
from d3argus.schemas.finding import (
    Category,
    Confidence,
    DependencyEvidence,
    FindingKind,
    Reachability,
    Remediation,
    ScannerSource,
    Severity,
    VerificationStatus,
)

CACHE_ENV = "OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY"
_GITHUB_SEVERITY = {
    "CRITICAL": Severity.CRITICAL,
    "HIGH": Severity.HIGH,
    "MODERATE": Severity.MEDIUM,
    "MEDIUM": Severity.MEDIUM,
    "LOW": Severity.LOW,
}


def severity_from_score(score: str | None) -> Severity | None:
    try:
        value = float(score) if score else None
    except ValueError:
        return None
    if value is None:
        return None
    if value >= 9.0:
        return Severity.CRITICAL
    if value >= 7.0:
        return Severity.HIGH
    if value >= 4.0:
        return Severity.MEDIUM
    return Severity.LOW if value > 0 else Severity.INFO


def database_date(cache: Path) -> datetime | None:
    stamps = [p.stat().st_mtime for p in cache.rglob("*.zip") if p.is_file()]
    return datetime.fromtimestamp(max(stamps), UTC) if stamps else None


class OsvAdapter:
    name = "osv-scanner"
    executables = ("osv-scanner",)
    version_args = ("--version",)
    env: Mapping[str, str] = MappingProxyType({})

    def scan(self, ctx: ScanContext, executable: str, version: str) -> AdapterResult:
        ctx.advisory_cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        args = [
            "scan",
            "source",
            "--recursive",
            "--format",
            "json",
            "--allow-no-lockfiles",
            "--offline-vulnerabilities",
        ]
        args += ["--download-offline-databases"] if ctx.update_advisories else ["--offline"]
        run = run_tool(
            executable,
            [*args, str(ctx.tree)],
            workdir=ctx.workdir / "osv",
            timeout=ctx.timeout,
            extra_env={CACHE_ENV: str(ctx.advisory_cache)},
        )
        # 0: no vulnerabilities, 1: vulnerabilities found, 128: no packages found
        if (failure := run_failure(run, (0, 1, 128))) is not None:
            if database_date(ctx.advisory_cache) is None:
                failure.detail = (
                    "no local advisory database; run once with --update-advisories to download it"
                )
            return failure
        if run.returncode == 128 or not run.stdout.strip():
            return AdapterResult(
                ToolStatus.OK, notes=["no lockfiles found"], duration_ms=run.duration_ms
            )
        try:
            data = parse_json(run.stdout)
        except ValueError:
            return parse_error(run, "osv-scanner output is not valid JSON")

        db_date = database_date(ctx.advisory_cache)
        if db_date is None:
            return AdapterResult(
                ToolStatus.FAILED,
                detail="no local advisory database; run once with --update-advisories",
                duration_ms=run.duration_ms,
            )
        findings, notes = [], [f"advisory database date: {db_date.date().isoformat()}"]
        for result in (data or {}).get("results") or []:
            manifest = ctx.relpath(str((result.get("source") or {}).get("path") or ""))
            if manifest is None:
                notes.append("a result referenced a lockfile outside the snapshot and was ignored")
                continue
            for package in result.get("packages") or []:
                findings.extend(self._package(ctx, package, manifest, version, db_date))
        return AdapterResult(ToolStatus.OK, findings, notes=notes, duration_ms=run.duration_ms)

    def _package(
        self,
        ctx: ScanContext,
        package: dict[str, Any],
        manifest: str,
        version: str,
        db_date: datetime,
    ) -> list[Any]:
        info = package.get("package") or {}
        name, pkg_version = str(info.get("name") or "?"), str(info.get("version") or "?")
        ecosystem = str(info.get("ecosystem") or "?")
        vulns = {str(v.get("id")): v for v in package.get("vulnerabilities") or []}
        out = []
        for group in package.get("groups") or []:
            ids = sorted(str(i) for i in group.get("ids") or [])
            if not ids:
                continue
            advisory = ids[0]
            aliases = {str(a) for a in group.get("aliases") or []} | set(ids)
            vuln = vulns.get(advisory) or {}
            specific = vuln.get("database_specific") or {}
            severity = (
                severity_from_score(group.get("max_severity"))
                or _GITHUB_SEVERITY.get(str(specific.get("severity") or "").upper())
                or Severity.MEDIUM
            )
            summary = str(vuln.get("summary") or vuln.get("details") or advisory)[:500]
            out.append(
                make_finding(
                    ctx,
                    fingerprint_value=fingerprint(
                        Category.SUPPLY_CHAIN, "osv", ecosystem, name, advisory, manifest
                    ),
                    title=f"{name} {pkg_version} is affected by {advisory}",
                    description=(
                        f"{summary}\n\nThe resolved version {pkg_version} of {name} ({ecosystem}) "
                        f"in {manifest} falls within the affected range of {advisory}. Whether the "
                        "vulnerable code is reachable from this application was not assessed."
                    ),
                    category=Category.SUPPLY_CHAIN,
                    kind=FindingKind.VULNERABILITY,
                    severity=severity,
                    confidence=Confidence.HIGH,
                    status=VerificationStatus.CONFIRMED,
                    evidence=[
                        DependencyEvidence(
                            ecosystem=ecosystem,
                            package=name,
                            version=pkg_version,
                            manifest_path=manifest,
                            advisory_id=advisory,
                            advisory_source="osv",
                            database_date=db_date,
                        ),
                    ],
                    source=ScannerSource(tool="osv-scanner", version=version, rule=advisory),
                    cwe=[c for c in specific.get("cwe_ids") or [] if str(c).startswith("CWE-")],
                    owasp=["A06:2021"],
                    cve=sorted(a for a in aliases if a.startswith("CVE-")),
                    reachability=Reachability.NOT_ASSESSED,
                    remediation=Remediation(
                        beginner=(
                            f"Your project uses {name} {pkg_version}, which has a known security "
                            "problem. Update it to a version where the advisory is fixed and run "
                            "your tests."
                        ),
                        professional=(
                            f"Upgrade {name} to a release outside the affected range of {advisory}"
                            " (see the advisory for fixed versions), regenerate the lockfile, and "
                            "check whether the vulnerable code path is used to prioritize."
                        ),
                        acceptance_criteria=[
                            f"The lockfile resolves {name} to a version not affected by {advisory}",
                        ],
                    ),
                ),
            )
        return out
