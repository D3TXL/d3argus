"""The audit lifecycle as an explicit state machine.

Every transition is persisted before the next stage starts, so an interrupted audit always shows
where it stopped. See docs/architecture/overview.md#audit-lifecycle.
"""

from enum import StrEnum


class AuditState(StrEnum):
    CREATED = "created"
    SNAPSHOT = "snapshot"
    INVENTORY = "inventory"
    CONTEXT_BUILDING = "context_building"
    STATIC_ANALYSIS = "static_analysis"
    AI_REVIEW = "ai_review"
    VERIFICATION = "verification"
    RISK_ASSESSMENT = "risk_assessment"
    REPORTING = "reporting"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


TERMINAL = frozenset(
    {AuditState.COMPLETED, AuditState.PARTIAL, AuditState.FAILED, AuditState.CANCELLED},
)

_FORWARD: dict[AuditState, frozenset[AuditState]] = {
    AuditState.CREATED: frozenset({AuditState.SNAPSHOT}),
    AuditState.SNAPSHOT: frozenset({AuditState.INVENTORY}),
    AuditState.INVENTORY: frozenset({AuditState.CONTEXT_BUILDING}),
    AuditState.CONTEXT_BUILDING: frozenset({AuditState.STATIC_ANALYSIS}),
    AuditState.STATIC_ANALYSIS: frozenset({AuditState.AI_REVIEW, AuditState.VERIFICATION}),
    AuditState.AI_REVIEW: frozenset({AuditState.VERIFICATION}),
    AuditState.VERIFICATION: frozenset({AuditState.RISK_ASSESSMENT}),
    AuditState.RISK_ASSESSMENT: frozenset({AuditState.REPORTING}),
    AuditState.REPORTING: frozenset({AuditState.COMPLETED, AuditState.PARTIAL}),
}


class InvalidTransitionError(Exception):
    pass


def can_transition(current: AuditState, target: AuditState) -> bool:
    if current in TERMINAL:
        return False
    if target in (AuditState.FAILED, AuditState.CANCELLED):
        return True
    return target in _FORWARD.get(current, frozenset())


def check_transition(current: AuditState, target: AuditState) -> None:
    if not can_transition(current, target):
        raise InvalidTransitionError(f"cannot move from {current} to {target}")
