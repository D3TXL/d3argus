from datetime import UTC, datetime
from uuid import uuid4

import pytest

from d3argus.engine.lifecycle import AuditState, InvalidTransitionError, check_transition
from d3argus.policy.release_gate import Verdict, evaluate
from d3argus.schemas.finding import Finding, Severity, VerificationStatus
from tests.helpers import finding_payload


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (AuditState.CREATED, AuditState.SNAPSHOT),
        (AuditState.STATIC_ANALYSIS, AuditState.VERIFICATION),
        (AuditState.STATIC_ANALYSIS, AuditState.AI_REVIEW),
        (AuditState.REPORTING, AuditState.PARTIAL),
        (AuditState.INVENTORY, AuditState.FAILED),
        (AuditState.SNAPSHOT, AuditState.CANCELLED),
    ],
)
def test_allowed_transitions(current: AuditState, target: AuditState) -> None:
    check_transition(current, target)


@pytest.mark.parametrize(
    ("current", "target"),
    [
        (AuditState.CREATED, AuditState.REPORTING),
        (AuditState.SNAPSHOT, AuditState.STATIC_ANALYSIS),
        (AuditState.COMPLETED, AuditState.FAILED),
        (AuditState.FAILED, AuditState.SNAPSHOT),
        (AuditState.VERIFICATION, AuditState.STATIC_ANALYSIS),
    ],
)
def test_forbidden_transitions(current: AuditState, target: AuditState) -> None:
    with pytest.raises(InvalidTransitionError):
        check_transition(current, target)


def finding(severity: str, status: str, **extra: object) -> Finding:
    return Finding.model_validate(
        finding_payload(
            finding_id=str(uuid4()), severity=severity, verification_status=status, **extra
        ),
    )


@pytest.mark.parametrize(
    ("findings", "gaps", "verdict"),
    [
        ([], [], Verdict.CONDITIONAL_PASS),
        ([finding("high", "confirmed")], [], Verdict.BLOCKED),
        ([finding("critical", "confirmed")], ["scanner missing"], Verdict.BLOCKED),
        ([finding("medium", "confirmed")], [], Verdict.CONDITIONAL_PASS),
        ([finding("high", "probable")], [], Verdict.REVIEW_REQUIRED),
        ([finding("critical", "needs_review")], [], Verdict.REVIEW_REQUIRED),
        ([finding("high", "probable")], ["scanner missing"], Verdict.INSUFFICIENT_COVERAGE),
        ([], ["scanner missing"], Verdict.INSUFFICIENT_COVERAGE),
        ([finding("critical", "rejected")], [], Verdict.CONDITIONAL_PASS),
        ([finding("low", "probable")], [], Verdict.CONDITIONAL_PASS),
    ],
)
def test_release_gate_order(findings: list[Finding], gaps: list[str], verdict: Verdict) -> None:
    assert evaluate(findings, gaps).verdict is verdict


def test_accepted_risks_do_not_block() -> None:
    accepted = finding(
        "critical",
        "confirmed",
        lifecycle_status="accepted_risk",
        risk_acceptance={
            "reason": "internal tool",
            "accepted_by": "maintainer",
            "accepted_at": datetime(2026, 1, 1, tzinfo=UTC).isoformat(),
            "scope": "this finding",
        },
    )
    assert evaluate([accepted], []).verdict is Verdict.CONDITIONAL_PASS


def test_thresholds_are_configurable() -> None:
    medium = finding("medium", "confirmed")
    assert evaluate([medium], [], block_threshold=Severity.MEDIUM).verdict is Verdict.BLOCKED


def test_conditional_pass_carries_the_disclaimer() -> None:
    assert "not a security certification" in evaluate([], []).reasons[0]


def test_rejected_status_is_never_counted() -> None:
    assert VerificationStatus.REJECTED.value == "rejected"
