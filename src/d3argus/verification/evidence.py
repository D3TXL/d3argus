"""Evidence validation: every claim is checked against the snapshot it refers to.

This is the deterministic part of verification. It runs on every finding, whatever produced it.
A finding whose evidence does not hold up is rejected, never deleted: it stays in the record with
the reason.
"""

from datetime import datetime
from pathlib import Path

from d3argus.scanners.base import normalized_sha256
from d3argus.schemas.finding import (
    CodeSpanEvidence,
    ConfigEvidence,
    DependencyEvidence,
    Finding,
    VerificationStatus,
    VerificationStep,
)


def _span_problem(evidence: CodeSpanEvidence, tree: Path, files: set[str]) -> str | None:
    if evidence.path not in files:
        return f"{evidence.path} is not part of the audited snapshot"
    try:
        lines = (tree / evidence.path).read_bytes().decode("utf-8", errors="replace").splitlines()
    except OSError:
        return f"{evidence.path} could not be read from the snapshot"
    if evidence.end_line > len(lines):
        return f"lines {evidence.start_line}-{evidence.end_line} do not exist in {evidence.path}"
    actual = normalized_sha256(lines[evidence.start_line - 1 : evidence.end_line])
    if actual != evidence.sha256:
        return f"quoted lines do not match {evidence.path}:{evidence.start_line}"
    return None


def validate_evidence(finding: Finding, tree: Path, files: set[str], now: datetime) -> Finding:
    problems: list[str] = []
    for item in finding.evidence:
        if isinstance(item, CodeSpanEvidence):
            problem = _span_problem(item, tree, files)
        elif isinstance(item, DependencyEvidence):
            problem = (
                None if item.manifest_path in files else f"{item.manifest_path} not in snapshot"
            )
        elif isinstance(item, ConfigEvidence):
            problem = None if item.path in files else f"{item.path} not in snapshot"
        else:
            problem = None
        if problem:
            problems.append(problem)
    step = VerificationStep(
        step="evidence_validation",
        result="failed" if problems else "passed",
        at=now,
        reason="; ".join(problems)[:20_000] or None,
    )
    update: dict[str, object] = {"verification_history": [*finding.verification_history, step]}
    if problems:
        update["verification_status"] = VerificationStatus.REJECTED
    return finding.model_copy(update=update)


def deduplicate(findings: list[Finding]) -> tuple[list[Finding], int]:
    """Drop exact repeats (same fingerprint). Distinct issues in one file are never merged."""
    seen: set[str] = set()
    unique: list[Finding] = []
    for finding in findings:
        if finding.fingerprint in seen:
            continue
        seen.add(finding.fingerprint)
        unique.append(finding)
    return unique, len(findings) - len(unique)
