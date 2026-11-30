"""Configuration issues in Dockerfiles and infrastructure as code."""

from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from d3argus.scanners.base import (
    AdapterResult,
    ScanContext,
    ToolStatus,
    fingerprint,
    make_finding,
    normalized_sha256,
    parse_json,
    result_hash,
)
from d3argus.scanners.common import parse_error, run_failure
from d3argus.scanners.runner import run_tool
from d3argus.schemas.finding import (
    Category,
    Confidence,
    ConfigEvidence,
    Evidence,
    FindingKind,
    Location,
    Remediation,
    ScannerResultEvidence,
    ScannerSource,
    Severity,
    VerificationStatus,
)

_SEVERITY = {
    "CRITICAL": Severity.CRITICAL,
    "HIGH": Severity.HIGH,
    "MEDIUM": Severity.MEDIUM,
    "LOW": Severity.LOW,
    "UNKNOWN": Severity.INFO,
}


class TrivyAdapter:
    name = "trivy"
    executables = ("trivy",)
    version_args = ("--version",)
    env: Mapping[str, str] = MappingProxyType({})

    def scan(self, ctx: ScanContext, executable: str, version: str) -> AdapterResult:
        run = run_tool(
            executable,
            [
                "config",
                "--format",
                "json",
                "--quiet",
                "--skip-check-update",
                "--exit-code",
                "0",
                str(ctx.tree),
            ],
            workdir=ctx.workdir / "trivy",
            timeout=ctx.timeout,
            extra_env={
                "TRIVY_CACHE_DIR": str(ctx.workdir / "trivy" / "cache"),
                "TRIVY_DISABLE_VEX_NOTICE": "true",
            },
        )
        if (failure := run_failure(run, (0,))) is not None:
            return failure
        try:
            data = parse_json(run.stdout) or {}
        except ValueError:
            return parse_error(run, "trivy output is not valid JSON")
        findings, notes = [], []
        for result in data.get("Results") or []:
            path = ctx.relpath(str(result.get("Target") or ""))
            if path is None:
                notes.append("a result referenced a path outside the snapshot and was ignored")
                continue
            for issue in result.get("Misconfigurations") or []:
                if issue.get("Status", "FAIL") != "FAIL":
                    continue
                findings.append(self._finding(ctx, path, issue, version))
        return AdapterResult(ToolStatus.OK, findings, notes=notes, duration_ms=run.duration_ms)

    def _finding(self, ctx: ScanContext, path: str, issue: dict[str, Any], version: str) -> Any:
        check = str(issue.get("ID") or issue.get("AVDID") or "unknown")
        cause = issue.get("CauseMetadata") or {}
        start, end = int(cause.get("StartLine") or 0), int(cause.get("EndLine") or 0)
        span = ctx.code_span(path, start, max(start, end)) if start else None
        lines = ctx.read_lines(path, start, max(start, end)) if start else None
        severity = _SEVERITY.get(str(issue.get("Severity") or "").upper(), Severity.MEDIUM)
        evidence: list[Evidence] = [span] if span else [ConfigEvidence(path=path, key_path=check)]
        evidence.append(
            ScannerResultEvidence(
                tool="trivy",
                tool_version=version,
                rule_id=check,
                result_sha256=result_hash([check, path, start, end]),
            ),
        )
        anchor = normalized_sha256(lines) if lines else str(cause.get("Resource") or "")
        title = str(issue.get("Title") or check)
        return make_finding(
            ctx,
            fingerprint_value=fingerprint(Category.MISCONFIGURATION, "trivy", check, path, anchor),
            title=f"{title} ({check})",
            description=str(issue.get("Message") or issue.get("Description") or title),
            category=Category.MISCONFIGURATION,
            kind=(
                FindingKind.VULNERABILITY
                if severity in (Severity.CRITICAL, Severity.HIGH)
                else FindingKind.HARDENING
            ),
            severity=severity,
            confidence=Confidence.HIGH,
            status=VerificationStatus.CONFIRMED,
            evidence=evidence,
            source=ScannerSource(tool="trivy", version=version, rule=check),
            locations=[Location(path=path, start_line=start, end_line=max(start, end))]
            if start
            else [],
            remediation=Remediation(
                beginner=str(issue.get("Resolution") or "Follow the linked guidance to fix this."),
                professional=str(issue.get("Description") or issue.get("Resolution") or ""),
            ),
            preconditions=["This file is used to build or deploy the application"],
        )
