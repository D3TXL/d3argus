"""The production-readiness verdict (ADR-0004), evaluated in a fixed order."""

from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from d3argus.schemas.finding import Finding, LifecycleStatus, Severity, VerificationStatus

SEVERITY_RANK = {
    Severity.INFO: 0,
    Severity.LOW: 1,
    Severity.MEDIUM: 2,
    Severity.HIGH: 3,
    Severity.CRITICAL: 4,
}

DISCLAIMER = (
    "No blocking issues were found within the scope and limits of this audit. "
    "This is not a security certification."
)


class Verdict(StrEnum):
    BLOCKED = "blocked"
    INSUFFICIENT_COVERAGE = "insufficient_coverage"
    REVIEW_REQUIRED = "review_required"
    CONDITIONAL_PASS = "conditional_pass"  # noqa: S105 - not a password


class GateResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    verdict: Verdict
    reasons: list[str]
    block_threshold: Severity
    review_threshold: Severity


def at_least(severity: Severity, threshold: Severity) -> bool:
    return SEVERITY_RANK[severity] >= SEVERITY_RANK[threshold]


def evaluate(
    findings: list[Finding],
    coverage_gaps: list[str],
    *,
    block_threshold: Severity = Severity.HIGH,
    review_threshold: Severity = Severity.HIGH,
) -> GateResult:
    active = [f for f in findings if f.lifecycle_status is not LifecycleStatus.ACCEPTED_RISK]
    blocking = [
        f
        for f in active
        if f.verification_status is VerificationStatus.CONFIRMED
        and at_least(f.severity, block_threshold)
    ]
    unresolved = [
        f
        for f in active
        if f.verification_status in (VerificationStatus.PROBABLE, VerificationStatus.NEEDS_REVIEW)
        and at_least(f.severity, review_threshold)
    ]

    def result(verdict: Verdict, reasons: list[str]) -> GateResult:
        return GateResult(
            verdict=verdict,
            reasons=reasons,
            block_threshold=block_threshold,
            review_threshold=review_threshold,
        )

    if blocking:
        return result(
            Verdict.BLOCKED,
            [f"{len(blocking)} confirmed finding(s) at or above {block_threshold.value}"],
        )
    if coverage_gaps:
        return result(Verdict.INSUFFICIENT_COVERAGE, list(coverage_gaps))
    if unresolved:
        return result(
            Verdict.REVIEW_REQUIRED,
            [f"{len(unresolved)} unconfirmed finding(s) at or above {review_threshold.value}"],
        )
    return result(Verdict.CONDITIONAL_PASS, [DISCLAIMER])
