"""Secrets in the snapshot and, from a sanitized clone, in git history."""

import os
from collections.abc import Mapping
from types import MappingProxyType
from typing import Any

from d3argus.scanners.base import (
    AdapterResult,
    ScanContext,
    ToolStatus,
    fingerprint,
    make_finding,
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

LOW_PRECISION_RULES = frozenset({"generic-api-key"})

REMEDIATION = Remediation(
    beginner=(
        "A password, key or token is written directly in your code. Anyone who can read the code "
        "can use it. Treat it as leaked: create a new one in the service it belongs to, delete the "
        "old one, and load the new value from an environment variable or a secret manager."
    ),
    professional=(
        "Revoke or rotate the credential first; removing it from the code does not undo the "
        "exposure, and it stays in git history. Move it to a secret store, inject it at runtime, "
        "and rewrite history only if the repository is shared. Add a pre-commit secret scan."
    ),
    acceptance_criteria=[
        "The old credential is revoked at the provider",
        "The value no longer appears in the working tree",
        "A new audit reports no secret at this location",
    ],
)


def _git_env() -> dict[str, str]:
    return {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": os.devnull, "GIT_TERMINAL_PROMPT": "0"}


class GitleaksAdapter:
    name = "gitleaks"
    executables = ("gitleaks",)
    version_args = ("version",)
    env: Mapping[str, str] = MappingProxyType({})

    def _run(self, ctx: ScanContext, executable: str, mode: str, target: str) -> Any:
        max_mb = max(1, ctx.manifest.limits.max_file_size_bytes // (1024 * 1024))
        return run_tool(
            executable,
            [
                mode,
                "--report-format",
                "json",
                "--report-path",
                "-",
                "--no-banner",
                "--log-level",
                "error",
                "--exit-code",
                "0",
                "--max-target-megabytes",
                str(max_mb),
                target,
            ],
            workdir=ctx.workdir / f"gitleaks-{mode}",
            timeout=ctx.timeout,
            extra_env=_git_env(),
        )

    def scan(self, ctx: ScanContext, executable: str, version: str) -> AdapterResult:
        run = self._run(ctx, executable, "dir", str(ctx.tree))
        if (failure := run_failure(run, (0,))) is not None:
            return failure
        try:
            items = parse_json(run.stdout) or []
        except ValueError:
            return parse_error(run, "gitleaks output is not valid JSON")
        if not isinstance(items, list):
            return parse_error(run, "unexpected gitleaks output")

        findings, notes, seen = [], [], set()
        duration = run.duration_ms
        for item in items:
            finding = self._finding(ctx, item, version, history=False)
            if finding is None:
                notes.append("a result referenced a path outside the snapshot and was ignored")
                continue
            seen.add(finding.fingerprint)
            findings.append(finding)

        if ctx.history_clone is not None:
            history = self._run(ctx, executable, "git", str(ctx.history_clone))
            duration += history.duration_ms
            failure = run_failure(history, (0,))
            if failure is not None:
                notes.append(f"history scan failed: {failure.detail}")
            else:
                try:
                    history_items = parse_json(history.stdout) or []
                except ValueError:
                    history_items = []
                    notes.append("history scan output was not valid JSON")
                for item in history_items if isinstance(history_items, list) else []:
                    finding = self._finding(ctx, item, version, history=True)
                    if finding is not None and finding.fingerprint not in seen:
                        seen.add(finding.fingerprint)
                        findings.append(finding)
        return AdapterResult(ToolStatus.OK, findings, notes=notes, duration_ms=duration)

    def _finding(self, ctx: ScanContext, item: Any, version: str, *, history: bool) -> Any:
        if not isinstance(item, dict):
            return None
        rule = str(item.get("RuleID") or "unknown")
        secret = str(item.get("Secret") or "")
        base = ctx.history_clone if history else ctx.tree
        path = ctx.relpath(str(item.get("File") or ""), base=None if history else base)
        if path is None:
            return None
        if secret:
            ctx.redactor.add(secret)
        secret_id = ctx.fingerprinter.fingerprint(secret) if secret else result_hash(item)
        start = int(item.get("StartLine") or 1)
        end = max(start, int(item.get("EndLine") or start))
        commit = str(item.get("Commit") or "")[:40]

        evidence: list[Evidence] = []
        span = None if history else ctx.code_span(path, start, end)
        if span is not None:
            evidence.append(span)
        evidence.append(
            ScannerResultEvidence(
                tool="gitleaks",
                tool_version=version,
                rule_id=rule,
                result_sha256=result_hash([rule, path, commit, secret_id]),
            ),
        )
        precise = rule not in LOW_PRECISION_RULES
        where = f"commit {commit[:12]} ({path})" if history else path
        description = (
            f"A value matching the gitleaks rule '{rule}' was found in {where}. "
            + (
                "It is no longer in the current files but remains in git history. "
                if history
                else ""
            )
            + "Assume it is compromised: rotate it, then remove it."
        )
        return make_finding(
            ctx,
            fingerprint_value=fingerprint(Category.SECRETS, "gitleaks", rule, path, secret_id),
            title=f"Secret in {'git history' if history else 'source'}: {rule}",
            description=description,
            category=Category.SECRETS,
            kind=FindingKind.VULNERABILITY,
            severity=Severity.HIGH,
            confidence=Confidence.HIGH if precise else Confidence.LOW,
            status=VerificationStatus.CONFIRMED if precise else VerificationStatus.PROBABLE,
            evidence=evidence,
            source=ScannerSource(tool="gitleaks", version=version, rule=rule),
            locations=[Location(path=path, start_line=start, end_line=end)],
            cwe=["CWE-798"],
            owasp=["A07:2021"],
            remediation=REMEDIATION,
            impact="Anyone with read access to the code or its history can use the credential.",
        )
