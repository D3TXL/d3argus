import json
from pathlib import Path
from typing import Any

import pytest
from pydantic import ValidationError

from d3argus.schemas.export import EXPORTS, render
from d3argus.schemas.finding import Finding
from tests.helpers import NOW, finding_payload

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_valid_finding_round_trips_through_json() -> None:
    finding = Finding.model_validate(finding_payload())
    assert Finding.model_validate_json(finding.model_dump_json()) == finding
    assert finding.schema_version == "finding/v1"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"unexpected": True}, "Extra inputs"),
        ({"fingerprint": "abc"}, "pattern"),
        ({"cwe": ["639"]}, "pattern"),
        ({"evidence": []}, "at least 1"),
        ({"sources": []}, "at least 1"),
        (
            {"locations": [{"path": "../etc/passwd", "start_line": 1, "end_line": 1}]},
            "segment",
        ),
        (
            {"locations": [{"path": "a.py", "start_line": 9, "end_line": 3}]},
            "end_line",
        ),
        ({"cve": ["CVE-2024-12345"]}, "dependency advisory"),
        (
            {
                "verification_status": "confirmed",
                "evidence": [{"kind": "absence", "control": "ownership check", "searched": ["a"]}],
            },
            "absence evidence",
        ),
        ({"lifecycle_status": "accepted_risk"}, "risk_acceptance"),
        (
            {"cvss": {"status": "computed", "vector": None, "score": None}},
            "vector and a score",
        ),
        ({"cvss": {"status": "unavailable", "score": 7.5}}, "must not carry"),
        (
            {
                "sources": [
                    {
                        "type": "role",
                        "role_id": "ADMIN",
                        "provider": "x",
                        "model": "y",
                        "prompt_version": "1",
                    },
                ],
            },
            "pattern",
        ),
    ],
)
def test_invariants_are_enforced(overrides: dict[str, Any], message: str) -> None:
    with pytest.raises(ValidationError, match=message):
        Finding.model_validate(finding_payload(**overrides))


def test_cve_is_allowed_with_dependency_evidence() -> None:
    dependency = {
        "kind": "dependency",
        "ecosystem": "npm",
        "package": "example-lib",
        "version": "1.2.3",
        "manifest_path": "package-lock.json",
        "advisory_id": "GHSA-xxxx-xxxx-xxxx",
        "advisory_source": "osv",
        "database_date": NOW.isoformat(),
    }
    finding = Finding.model_validate(
        finding_payload(cve=["CVE-2024-12345"], evidence=[dependency], category="supply_chain"),
    )
    assert finding.cve == ["CVE-2024-12345"]


def test_accepted_risk_requires_an_expiry_after_acceptance() -> None:
    acceptance = {
        "reason": "Internal tool behind VPN",
        "accepted_by": "maintainer",
        "accepted_at": NOW.isoformat(),
        "scope": "this finding",
        "expires_at": NOW.isoformat(),
    }
    with pytest.raises(ValidationError, match="expires_at"):
        Finding.model_validate(
            finding_payload(lifecycle_status="accepted_risk", risk_acceptance=acceptance),
        )


@pytest.mark.parametrize("name", sorted(EXPORTS))
def test_committed_json_schema_is_up_to_date(name: str) -> None:
    committed = (REPO_ROOT / "schemas" / name).read_text(encoding="utf-8")
    assert committed == render(name, EXPORTS[name]), (
        "schema drift: run `uv run python -m d3argus.schemas.export`"
    )
    assert json.loads(committed)["$id"].endswith(name)
