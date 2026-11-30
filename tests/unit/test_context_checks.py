"""Review hypotheses drawn from routes. Each one is absence-based and never confirmed."""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from d3argus.config.models import ScopeConfig
from d3argus.context.checks import (
    UNGUARDED,
    UNSCOPED,
    WEBHOOK,
    unguarded_route,
    unscoped_record_access,
    unverified_webhook,
)
from d3argus.context.heuristics import tags_for
from d3argus.context.model import DataAccess, Guard, Route, SourceRef
from d3argus.engine.audit import _revision
from d3argus.redaction.secrets import Redactor, SecretFingerprinter
from d3argus.scanners.base import ScanContext
from d3argus.schemas.finding import (
    AbsenceEvidence,
    CodeSpanEvidence,
    Finding,
    ScannerSource,
    Severity,
    VerificationStatus,
)
from d3argus.workspace.walker import build_manifest
from tests.helpers import write

HANDLER = "routes.ts"


@pytest.fixture
def ctx(tmp_path: Path) -> ScanContext:
    write(tmp_path, HANDLER, "".join(f"line {i}\n" for i in range(1, 31)))
    manifest = build_manifest(tmp_path, ScopeConfig())
    return ScanContext(
        scan_id=uuid4(),
        tree=tmp_path,
        workdir=tmp_path / "w",
        manifest=manifest,
        revision=_revision(manifest),
        timeout=30,
        fingerprinter=SecretFingerprinter(b"k" * 32),
        redactor=Redactor(),
        advisory_cache=tmp_path / "c",
        update_advisories=False,
        now=datetime(2026, 11, 30, tzinfo=UTC),
    )


def rule_of(finding: Finding) -> str:
    source = finding.sources[0]
    assert isinstance(source, ScannerSource)
    return source.rule


def route(method: str, path: str, *, line: int = 3, **extra: Any) -> Route:
    return Route(
        framework="express",
        method=method,
        path=path,
        handler=SourceRef(path=HANDLER, line=line, symbol="handler"),
        tags=tags_for(path, method),
        **extra,
    )


GUARD = Guard(kind="middleware", name="requireAuth", ref=SourceRef(path=HANDLER, line=1))
BY_ID = DataAccess(
    kind="prisma",
    operation="findUnique",
    model="doc",
    ref=SourceRef(path=HANDLER, line=5),
    filters=["id"],
)


def test_unguarded_admin_route_is_high_and_needs_review(ctx: ScanContext) -> None:
    finding = unguarded_route(route("GET", "/admin/users"), ctx)
    assert finding is not None
    assert finding.severity is Severity.HIGH
    assert finding.verification_status is VerificationStatus.NEEDS_REVIEW
    assert rule_of(finding) == UNGUARDED
    assert isinstance(finding.evidence[0], CodeSpanEvidence)
    assert isinstance(finding.evidence[-1], AbsenceEvidence)
    assert finding.requires_dynamic_validation


@pytest.mark.parametrize(
    "candidate",
    [
        route("POST", "/login"),
        route("GET", "/healthz"),
        route("GET", "/products"),
        route("POST", "/api/items", guards=[GUARD]),
        route("POST", "/webhooks/stripe"),
    ],
)
def test_routes_that_do_not_need_a_guard_finding(candidate: Route, ctx: ScanContext) -> None:
    assert unguarded_route(candidate, ctx) is None


def test_unguarded_writes_and_reads_by_id_are_flagged(ctx: ScanContext) -> None:
    assert unguarded_route(route("POST", "/api/items"), ctx) is not None
    assert unguarded_route(route("GET", "/api/docs/:id", data_access=[BY_ID]), ctx) is not None
    assert unguarded_route(route("GET", "/api/docs/:id"), ctx) is None


def test_webhook_without_verification(ctx: ScanContext) -> None:
    finding = unverified_webhook(route("POST", "/webhooks/github"), ctx)
    assert finding is not None
    assert rule_of(finding) == WEBHOOK
    verified = route("POST", "/webhooks/github", signature_check=SourceRef(path=HANDLER, line=4))
    assert unverified_webhook(verified, ctx) is None
    signed = Guard(kind="middleware", name="verifyGithubSignature", ref=GUARD.ref)
    assert unverified_webhook(route("POST", "/webhooks/github", guards=[signed]), ctx) is None
    assert unverified_webhook(route("GET", "/webhooks/github"), ctx) is None


def test_record_access_without_owner_scope(ctx: ScanContext) -> None:
    finding = unscoped_record_access(
        route("GET", "/api/docs/:id", guards=[GUARD], data_access=[BY_ID]), ctx
    )
    assert finding is not None
    assert rule_of(finding) == UNSCOPED
    assert finding.locations[0].start_line == BY_ID.ref.line
    assert finding.cwe == ["CWE-639"]


@pytest.mark.parametrize(
    "extra",
    [
        {"data_access": [BY_ID.model_copy(update={"filters": ["id", "orgId"]})]},
        {"data_access": [BY_ID], "ownership_check": SourceRef(path=HANDLER, line=6)},
        {
            "data_access": [BY_ID],
            "guards": [GUARD, Guard(kind="middleware", name="requireRole", ref=GUARD.ref)],
        },
        {"data_access": [BY_ID.model_copy(update={"operation": "findMany"})]},
    ],
)
def test_scoped_or_privileged_access_is_not_flagged(
    extra: dict[str, Any], ctx: ScanContext
) -> None:
    extra.setdefault("guards", [GUARD])
    assert unscoped_record_access(route("GET", "/api/docs/:id", **extra), ctx) is None


def test_fingerprints_do_not_depend_on_line_numbers(ctx: ScanContext) -> None:
    first = unguarded_route(route("DELETE", "/api/items/:id", line=3), ctx)
    moved = unguarded_route(route("DELETE", "/api/items/:id", line=9), ctx)
    assert first is not None
    assert moved is not None
    assert first.fingerprint == moved.fingerprint
