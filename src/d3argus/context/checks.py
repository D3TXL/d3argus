"""Review hypotheses drawn from the application context.

Each check looks for a control that a route of its kind is expected to have and reports when it is
not found. That is absence evidence: the control may live somewhere the parser cannot follow. So
every finding here is ``needs_review`` with low confidence. It can ask for a human look; it can
never block a release on its own (ADR-0004).
"""

import re
from collections.abc import Callable

from d3argus import __version__
from d3argus.context.heuristics import OWNERSHIP_FIELD, WEBHOOK_VERIFY
from d3argus.context.model import ApplicationContext, DataAccess, Route
from d3argus.scanners.base import ScanContext, fingerprint, make_finding
from d3argus.schemas.finding import (
    AbsenceEvidence,
    Category,
    Confidence,
    Effort,
    Evidence,
    Finding,
    FindingKind,
    Location,
    Remediation,
    ScannerSource,
    Severity,
    VerificationStatus,
)

TOOL = "d3argus-context"
UNGUARDED = "context/unauthenticated-sensitive-route"
WEBHOOK = "context/unverified-webhook"
UNSCOPED = "context/unscoped-record-access"

_WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
_SINGLE_RECORD = {
    "findUnique",
    "findUniqueOrThrow",
    "findFirst",
    "findFirstOrThrow",
    "update",
    "upsert",
    "delete",
    "get",
    "first",
    "one",
    "one_or_none",
    "select",
}
_PRIVILEGED_GUARD = re.compile(r"admin|role|permission|superuser|staff|owner", re.IGNORECASE)
_SIGNATURE_GUARD = re.compile(r"signature|webhook|hmac|svix|stripe", re.IGNORECASE)
_ID_FIELD = re.compile(r"^(id|uuid|slug|[a-z]+(_id|Id|ID))$")


def _location(route: Route, line: int | None = None) -> Location:
    at = line or route.handler.line
    return Location(
        path=route.handler.path, start_line=at, end_line=at, symbol=route.handler.symbol
    )


def _code(ctx: ScanContext, path: str, line: int) -> list[Evidence]:
    for size in (4, 2, 1):
        span = ctx.code_span(path, line, line + size - 1)
        if span is not None:
            return [span]
    return []


def _finding(
    ctx: ScanContext,
    route: Route,
    *,
    rule: str,
    title: str,
    description: str,
    category: Category,
    severity: Severity,
    cwe: list[str],
    absence: AbsenceEvidence,
    remediation: Remediation,
    impact: str,
    line: int | None = None,
) -> Finding:
    evidence: list[Evidence] = [
        *_code(ctx, route.handler.path, line or route.handler.line),
        absence,
    ]
    return make_finding(
        ctx,
        fingerprint_value=fingerprint(category, rule, route.framework, route.method, route.path),
        title=title,
        description=description,
        category=category,
        kind=FindingKind.VULNERABILITY,
        severity=severity,
        confidence=Confidence.LOW,
        status=VerificationStatus.NEEDS_REVIEW,
        evidence=evidence,
        source=ScannerSource(tool=TOOL, version=__version__, rule=rule),
        locations=[_location(route, line)],
        cwe=cwe,
        owasp=["A01:2021"],
        remediation=remediation,
        impact=impact,
        requires_dynamic_validation=True,
    )


def _label(route: Route) -> str:
    if route.framework == "nextjs-action":
        return f"Server action {route.handler.symbol or route.path}"
    return f"{route.method} {route.path}"


# --- checks --------------------------------------------------------------------------------------


def unguarded_route(route: Route, ctx: ScanContext) -> Finding | None:
    tags = set(route.tags)
    if route.guarded or tags & {"public-by-design", "webhook"}:
        return None
    sensitive = bool(tags & {"admin", "payments", "sensitive"})
    writes = route.method in _WRITE_METHODS or (route.method == "ANY" and bool(route.data_access))
    reads_by_id = bool(route.data_access) and "by-identifier" in tags
    if not (sensitive or writes or reads_by_id):
        return None
    severity = Severity.HIGH if tags & {"admin", "payments", "destructive"} else Severity.MEDIUM
    return _finding(
        ctx,
        route,
        rule=UNGUARDED,
        title=f"No authentication check found for {_label(route)}",
        description=(
            f"{_label(route)} ({route.framework}) "
            + (
                "changes data"
                if writes
                else "reads data by identifier"
                if reads_by_id
                else "looks sensitive by its path"
            )
            + ", and no authentication or authorization check was found on the way to the "
            "handler: no guard middleware or dependency, no matching Next.js middleware, and no "
            "auth call in the handler body. The check may live somewhere the parser does not "
            "follow, such as a helper called from the handler or a proxy in front of the app."
        ),
        category=Category.ACCESS_CONTROL,
        severity=severity,
        cwe=["CWE-306", "CWE-862"],
        absence=AbsenceEvidence(
            control="authentication or authorization check",
            searched=[
                "route and router middleware or dependencies",
                "framework middleware with a matching matcher",
                "authentication calls in the handler body",
            ],
        ),
        remediation=Remediation(
            beginner=(
                "Make sure only signed-in users who are allowed to use this endpoint can call it. "
                "Check the session at the top of the handler and return 401 or 403 when it is "
                "missing."
            ),
            professional=(
                "Enforce authentication and authorization server-side for this route, either in "
                "the handler or in middleware that is guaranteed to cover it. If the route is "
                "public by design, record that decision so this finding can be dismissed."
            ),
            acceptance_criteria=[
                "An unauthenticated request receives 401",
                "A signed-in user without the required permission receives 403",
            ],
            effort=Effort.SMALL,
        ),
        impact="Anyone who can reach the application could call this endpoint.",
    )


def unverified_webhook(route: Route, ctx: ScanContext) -> Finding | None:
    if "webhook" not in route.tags or route.method not in {"POST", "PUT", "ANY"}:
        return None
    if route.signature_check is not None:
        return None
    if any(_SIGNATURE_GUARD.search(g.name) or WEBHOOK_VERIFY.search(g.name) for g in route.guards):
        return None
    return _finding(
        ctx,
        route,
        rule=WEBHOOK,
        title=f"No signature verification found for webhook {_label(route)}",
        description=(
            f"{_label(route)} looks like a webhook receiver, and no signature verification was "
            "found in its handler or middleware (for example Stripe's constructEvent, a webhook "
            "library's verify call, or a constant-time HMAC comparison). Without it, anyone who "
            "knows the URL can send forged events."
        ),
        category=Category.AUTHENTICATION,
        severity=Severity.HIGH,
        cwe=["CWE-345", "CWE-347"],
        absence=AbsenceEvidence(
            control="webhook signature verification",
            searched=[
                "signature verification calls in the handler body",
                "middleware on the route whose name refers to signatures or webhooks",
            ],
        ),
        remediation=Remediation(
            beginner=(
                "Check the signature header your provider sends with each event, using the "
                "provider's official library, before trusting the event."
            ),
            professional=(
                "Verify the provider signature over the raw request body with the provider SDK "
                "or a constant-time HMAC comparison, reject stale timestamps, and process each "
                "event id once."
            ),
            acceptance_criteria=[
                "A request with a missing or invalid signature is rejected with 400 or 401",
                "A replayed event is not processed twice",
            ],
            effort=Effort.SMALL,
        ),
        impact="Forged events could trigger state changes such as marking orders as paid.",
    )


def _unscoped_access(route: Route) -> DataAccess | None:
    for access in route.data_access:
        if access.kind not in ("prisma", "orm") or access.operation not in _SINGLE_RECORD:
            continue
        if not any(_ID_FIELD.match(f) for f in access.filters):
            continue
        if any(OWNERSHIP_FIELD.match(f) for f in access.filters):
            continue
        return access
    return None


def unscoped_record_access(route: Route, ctx: ScanContext) -> Finding | None:
    tags = set(route.tags)
    if not route.guarded or "by-identifier" not in tags or "admin" in tags:
        return None
    if route.ownership_check is not None:
        return None
    if any(_PRIVILEGED_GUARD.search(g.name) for g in route.guards):
        return None
    access = _unscoped_access(route)
    if access is None:
        return None
    writes = access.operation in {"update", "upsert", "delete"}
    model = access.model or "a record"
    return _finding(
        ctx,
        route,
        rule=UNSCOPED,
        title=f"{_label(route)} loads {model} by id without an owner or tenant filter",
        description=(
            f"{_label(route)} checks that the caller is signed in, then runs "
            f"{access.operation} on {model} filtered by {', '.join(access.filters)}. No owner or "
            "tenant field appears in the filter, and the handler never reads one afterwards. If "
            "identifiers can be guessed or leaked, one user may be able to "
            + ("change or delete" if writes else "read")
            + " another user's records (IDOR)."
        ),
        category=Category.ACCESS_CONTROL,
        severity=Severity.HIGH if writes else Severity.MEDIUM,
        cwe=["CWE-639"],
        absence=AbsenceEvidence(
            control="ownership or tenant scoping",
            searched=[
                "owner or tenant fields in the query filter",
                "reads of an owner or tenant field in the handler",
                "admin or role guards on the route",
            ],
        ),
        remediation=Remediation(
            beginner=(
                "When you look up a record by its id, also check that it belongs to the user "
                "(or their organization) making the request."
            ),
            professional=(
                "Scope the query by the caller's user or tenant id (for example "
                "where: { id, orgId: session.orgId }) or compare the owner after loading and "
                "return 404 when it does not match."
            ),
            acceptance_criteria=[
                "User A requesting user B's record by id receives 404 or 403",
            ],
            effort=Effort.SMALL,
        ),
        impact="Cross-user or cross-tenant access to records by identifier.",
        line=access.ref.line,
    )


CHECKS: tuple[Callable[[Route, ScanContext], Finding | None], ...] = (
    unguarded_route,
    unverified_webhook,
    unscoped_record_access,
)


def context_findings(context: ApplicationContext, ctx: ScanContext) -> list[Finding]:
    return [
        finding
        for route in context.routes
        for check in CHECKS
        if (finding := check(route, ctx)) is not None
    ]
