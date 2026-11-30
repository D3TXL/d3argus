"""Pattern-based code analysis with Opengrep or Semgrep CE and d3argus's own rules (ADR-0007)."""

import re
from collections.abc import Mapping
from importlib.resources import as_file, files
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
    Evidence,
    FindingKind,
    Location,
    Remediation,
    ScannerResultEvidence,
    ScannerSource,
    Severity,
    VerificationStatus,
)

_RULE_ID = re.compile(r"(d3a-[a-z0-9-]+)$")
_SEVERITY = {"ERROR": Severity.HIGH, "WARNING": Severity.MEDIUM, "INFO": Severity.LOW}


class SastAdapter:
    name = "sast"
    executables = ("opengrep", "semgrep")
    version_args = ("--version",)
    env: Mapping[str, str] = MappingProxyType(
        {"SEMGREP_ENABLE_VERSION_CHECK": "0", "SEMGREP_SEND_METRICS": "off"},
    )

    def scan(self, ctx: ScanContext, executable: str, version: str) -> AdapterResult:
        is_semgrep = executable.rsplit("/", 1)[-1].rsplit("\\", 1)[-1].startswith("semgrep")
        with as_file(files("d3argus") / "rules") as rules:
            args = [
                "scan",
                "--config",
                str(rules),
                "--json",
                "--quiet",
                "--no-git-ignore",
                "--timeout",
                "30",
                "--jobs",
                "4",
                "--max-target-bytes",
                str(ctx.manifest.limits.max_file_size_bytes),
            ]
            if is_semgrep:
                args += ["--metrics", "off", "--disable-version-check"]
            run = run_tool(
                executable,
                [*args, str(ctx.tree)],
                workdir=ctx.workdir / "sast",
                timeout=ctx.timeout,
                extra_env=self.env,
            )
        if (failure := run_failure(run, (0, 1))) is not None:
            return failure
        try:
            data = parse_json(run.stdout) or {}
        except ValueError:
            return parse_error(run, "SAST output is not valid JSON")

        findings, notes = [], []
        errors = data.get("errors") or []
        if errors:
            notes.append(f"{len(errors)} file(s) could not be fully analyzed by the SAST engine")
        for item in data.get("results") or []:
            finding = self._finding(ctx, item, executable.rsplit("/", 1)[-1], version)
            if finding is None:
                notes.append("a result was ignored (unknown rule or path outside the snapshot)")
            else:
                findings.append(finding)
        return AdapterResult(ToolStatus.OK, findings, notes=notes, duration_ms=run.duration_ms)

    def _finding(self, ctx: ScanContext, item: dict[str, Any], tool: str, version: str) -> Any:
        match = _RULE_ID.search(str(item.get("check_id") or ""))
        path = ctx.relpath(str(item.get("path") or ""))
        if match is None or path is None:
            return None
        rule = match.group(1)
        extra = item.get("extra") or {}
        meta = extra.get("metadata") or {}
        start = int((item.get("start") or {}).get("line") or 1)
        end = max(start, int((item.get("end") or {}).get("line") or start))
        span = ctx.code_span(path, start, end)
        if span is None:
            return None
        lines = ctx.read_lines(path, start, end) or []
        precise = meta.get("precision") == "high"
        try:
            category = Category(str(meta.get("category") or "other"))
        except ValueError:
            category = Category.OTHER
        severity = (
            Severity(str(meta["severity"]))
            if meta.get("severity") in Severity._value2member_map_
            else _SEVERITY.get(str(extra.get("severity")), Severity.MEDIUM)
        )
        remediation = meta.get("remediation") or {}
        evidence: list[Evidence] = [
            span,
            ScannerResultEvidence(
                tool=tool,
                tool_version=version,
                rule_id=rule,
                result_sha256=result_hash([rule, path, span.sha256]),
            ),
        ]
        return make_finding(
            ctx,
            fingerprint_value=fingerprint(category, "sast", rule, path, normalized_sha256(lines)),
            title=str(meta.get("title") or extra.get("message") or rule),
            description=str(extra.get("message") or rule),
            category=category,
            kind=FindingKind(str(meta.get("kind") or "vulnerability")),
            severity=severity,
            confidence=Confidence.HIGH if precise else Confidence.MEDIUM,
            status=VerificationStatus.CONFIRMED if precise else VerificationStatus.PROBABLE,
            evidence=evidence,
            source=ScannerSource(tool=tool, version=version, rule=rule),
            locations=[Location(path=path, start_line=start, end_line=end)],
            cwe=[str(c).split(":")[0] for c in _as_list(meta.get("cwe"))],
            owasp=[str(o).split(" ")[0] for o in _as_list(meta.get("owasp"))],
            remediation=Remediation(
                beginner=str(remediation.get("beginner") or ""),
                professional=str(remediation.get("professional") or ""),
            )
            if remediation
            else None,
            preconditions=[str(p) for p in _as_list(meta.get("preconditions"))],
        )


def _as_list(value: Any) -> list[Any]:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]
