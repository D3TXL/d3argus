"""The context engine against small apps whose routes are known (ground truth in expected.yml).

Each app mixes the patterns the engine claims to support. Precision and recall are measured on
(method, path, guarded) and must stay at or above 95%; findings must match exactly.
"""

from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
import yaml

from d3argus.config.models import ScopeConfig
from d3argus.context.builder import build_context
from d3argus.context.checks import CHECKS
from d3argus.context.model import ApplicationContext
from d3argus.engine.audit import _revision
from d3argus.redaction.secrets import Redactor, SecretFingerprinter
from d3argus.scanners.base import ScanContext
from d3argus.schemas.finding import (
    AbsenceEvidence,
    CodeSpanEvidence,
    Confidence,
    VerificationStatus,
)
from d3argus.workspace.walker import build_manifest

APPS = Path(__file__).resolve().parent.parent / "fixtures" / "apps"
NAMES = sorted(p.name for p in APPS.iterdir() if (p / "expected.yml").is_file())
THRESHOLD = 0.95


def _load(app: str) -> tuple[ApplicationContext, ScanContext, dict[str, Any]]:
    root = APPS / app
    manifest = build_manifest(root, ScopeConfig())
    ctx = ScanContext(
        scan_id=uuid4(),
        tree=root,
        workdir=root / ".unused",
        manifest=manifest,
        revision=_revision(manifest),
        timeout=30,
        fingerprinter=SecretFingerprinter(b"k" * 32),
        redactor=Redactor(),
        advisory_cache=root / ".unused",
        update_advisories=False,
        now=datetime(2026, 11, 30, tzinfo=UTC),
    )
    truth = yaml.safe_load((root / "expected.yml").read_text(encoding="utf-8"))
    return build_context(root, manifest), ctx, truth


def _score(found: set[Any], expected: set[Any]) -> tuple[float, float]:
    hits = len(found & expected)
    precision = hits / len(found) if found else 0.0
    recall = hits / len(expected) if expected else 1.0
    return precision, recall


def test_every_fixture_app_has_ground_truth() -> None:
    assert NAMES == ["express-api", "fastapi-service", "nextjs-saas"]


@pytest.mark.parametrize("app", NAMES)
def test_routes_and_guards_match_ground_truth(app: str) -> None:
    context, _, truth = _load(app)
    expected = {(r["method"], r["path"], r["guarded"]) for r in truth["routes"]}
    found = {(r.method, r.path, r.guarded) for r in context.routes}
    precision, recall = _score(found, expected)
    detail = f"unexpected={sorted(found - expected)} missed={sorted(expected - found)}"
    assert precision >= THRESHOLD, detail
    assert recall >= THRESHOLD, detail
    assert not context.parse_errors


@pytest.mark.parametrize("app", NAMES)
def test_findings_match_ground_truth(app: str) -> None:
    context, ctx, truth = _load(app)
    expected = {(f["rule"], f["method"], f["path"]) for f in truth["findings"]}
    found = set()
    for route in context.routes:
        for check in CHECKS:
            finding = check(route, ctx)
            if finding is None:
                continue
            found.add((finding.sources[0].rule, route.method, route.path))  # type: ignore[union-attr]
            assert finding.verification_status is VerificationStatus.NEEDS_REVIEW
            assert finding.confidence is Confidence.LOW
            kinds = {type(e) for e in finding.evidence}
            assert kinds == {CodeSpanEvidence, AbsenceEvidence}
    assert found == expected


@pytest.mark.parametrize("app", NAMES)
def test_test_code_is_not_part_of_the_attack_surface(app: str) -> None:
    context, _, _ = _load(app)
    assert all("only-in-tests" not in r.path for r in context.routes)
    assert all("test" not in r.handler.path.split("/")[0] for r in context.routes)


def test_frameworks_are_detected_from_manifests() -> None:
    assert [f.name for f in _load("nextjs-saas")[0].frameworks] == ["nextjs"]
    assert [f.name for f in _load("express-api")[0].frameworks] == ["express"]
    assert [f.name for f in _load("fastapi-service")[0].frameworks] == ["fastapi"]


@pytest.mark.parametrize("app", NAMES)
def test_context_is_reproducible_and_every_edge_has_a_location(app: str) -> None:
    first, _, _ = _load(app)
    second, _, _ = _load(app)
    strip = {"notes"}  # the build time note differs between runs
    assert first.model_dump(exclude=strip) == second.model_dump(exclude=strip)
    for route in first.routes:
        assert (APPS / app / route.handler.path).is_file()
        for ref in [g.ref for g in route.guards] + [a.ref for a in route.data_access]:
            assert ref.line >= 1
            assert (APPS / app / ref.path).is_file()
