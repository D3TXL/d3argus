import json
import shutil
from datetime import date
from pathlib import Path

import pytest

from d3argus.appdirs import resolve_app_dirs
from d3argus.config.models import ScannersConfig, UserConfig
from d3argus.engine.audit import AuditOptions, run_audit
from d3argus.policy.release_gate import Verdict
from d3argus.scanners.base import ToolStatus
from d3argus.schemas.finding import LifecycleStatus, Severity, VerificationStatus
from d3argus.storage.db import Storage
from tests.fakes import FakeAdapter, Hit, always_found
from tests.helpers import write

ONLY_FAKE = UserConfig(scanners=ScannersConfig(enabled=["sast"], required=["sast"]))


def audit(root: Path, adapter: FakeAdapter, config: UserConfig = ONLY_FAKE):  # type: ignore[no-untyped-def]
    return run_audit(
        root,
        config,
        resolve_app_dirs(),
        options=AuditOptions(scan_history=False),
        adapters={"sast": adapter},
        locator=always_found,
    )


def test_confirmed_high_finding_blocks(repo: Path) -> None:
    write(repo, "app.py", "danger()\n")
    report = audit(repo, FakeAdapter("sast", [Hit("app.py", 1)]))
    assert report.gate.verdict is Verdict.BLOCKED
    assert report.state == "completed"
    assert len(report.findings) == 1


def test_clean_audit_is_only_a_conditional_pass(repo: Path) -> None:
    write(repo, "app.py", "print('ok')\n")
    report = audit(repo, FakeAdapter("sast"))
    assert report.gate.verdict is Verdict.CONDITIONAL_PASS
    assert "not a security certification" in report.gate.reasons[0]


def test_failed_required_scanner_means_insufficient_coverage(repo: Path) -> None:
    write(repo, "app.py", "print('ok')\n")
    report = audit(repo, FakeAdapter("sast", status=ToolStatus.TIMEOUT))
    assert report.gate.verdict is Verdict.INSUFFICIENT_COVERAGE
    assert report.state == "partial"
    assert "sast" in report.coverage_gaps[0]


def test_missing_scanner_is_a_gap_not_a_pass(repo: Path) -> None:
    write(repo, "app.py", "print('ok')\n")
    report = run_audit(
        repo,
        ONLY_FAKE,
        resolve_app_dirs(),
        options=AuditOptions(scan_history=False),
        adapters={"sast": FakeAdapter("sast")},
        locator=lambda adapter: None,
    )
    sast = next(run for run in report.tools if run.name == "sast")
    assert sast.status is ToolStatus.MISSING
    assert report.gate.verdict is Verdict.INSUFFICIENT_COVERAGE


def test_fingerprints_are_stable_and_history_is_tracked(repo: Path) -> None:
    target = write(repo, "app.py", "danger()\n")
    adapter = FakeAdapter("sast", [Hit("app.py", 1, severity=Severity.MEDIUM)])
    first = audit(repo, adapter)
    target.write_text("# a new first line\ndanger()\n")
    adapter.hits = [Hit("app.py", 2, severity=Severity.MEDIUM)]
    second = audit(repo, adapter)
    assert first.findings[0].fingerprint == second.findings[0].fingerprint
    assert second.findings[0].lifecycle_status is LifecycleStatus.OPEN
    assert second.findings[0].first_seen == first.findings[0].first_seen
    assert (second.changes.new, second.changes.recurring) == (0, 1)
    adapter.hits = []
    third = audit(repo, adapter)
    assert third.changes.resolved == 1


def test_everything_is_persisted(repo: Path) -> None:
    write(repo, "app.py", "danger()\n")
    report = audit(repo, FakeAdapter("sast", [Hit("app.py", 1)]))
    storage = Storage.open(resolve_app_dirs().data_dir / "d3argus.db")
    try:
        sid = str(report.scan_id)
        assert storage.findings(sid) == report.findings
        stored = storage.report(sid)
        assert stored is not None
        assert stored["gate"]["verdict"] == "blocked"
        states = [to for _, to, _ in storage.transitions(sid)]
        assert states == [
            "snapshot",
            "inventory",
            "context_building",
            "static_analysis",
            "verification",
            "risk_assessment",
            "reporting",
            "completed",
        ]
    finally:
        storage.close()


def test_snapshot_is_deleted_unless_kept(repo: Path) -> None:
    write(repo, "app.py", "x = 1\n")
    report = audit(repo, FakeAdapter("sast"))
    scans = resolve_app_dirs().data_dir / "scans" / str(report.scan_id)
    assert not (scans / "snapshot").exists()
    kept = UserConfig.model_validate(
        {
            "scanners": {"enabled": ["sast"], "required": ["sast"]},
            "retention": {"keep_snapshots": True},
        },
    )
    report = audit(repo, FakeAdapter("sast"), kept)
    snapshot = resolve_app_dirs().data_dir / "scans" / str(report.scan_id) / "snapshot"
    assert (snapshot / "app.py").read_text() == "x = 1\n"


def test_failures_are_recorded_as_failed(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    write(repo, "app.py", "x = 1\n")

    def explode(*_: object, **__: object) -> None:
        raise RuntimeError("boom")

    monkeypatch.setattr("d3argus.engine.audit.build_manifest", explode)
    with pytest.raises(RuntimeError):
        audit(repo, FakeAdapter("sast"))
    storage = Storage.open(resolve_app_dirs().data_dir / "d3argus.db")
    try:
        assert storage.list_scans()[0].state.value == "failed"
    finally:
        storage.close()


# --- real scanners, when installed -----------------------------------------------------------

SECRET = "ghp_" + "k3Jd9Qw2Lm5Xz8Vb1Nc4Rt7Yh0Ua6Ps3Df9G"


@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks not installed")
def test_real_secret_is_detected_and_never_stored_in_plaintext(repo: Path) -> None:
    write(repo, "lib/config.py", f'TOKEN = "{SECRET}"\n')
    config = UserConfig(scanners=ScannersConfig(enabled=["gitleaks"], required=["gitleaks"]))
    report = run_audit(repo, config, resolve_app_dirs(), options=AuditOptions(scan_history=False))
    assert report.gate.verdict is Verdict.BLOCKED
    assert any(f.category.value == "secrets" for f in report.findings)
    assert SECRET not in report.model_dump_json()
    data_dir = resolve_app_dirs().data_dir
    for path in data_dir.rglob("*"):
        if path.is_file():
            assert SECRET.encode() not in path.read_bytes(), f"plaintext secret in {path}"


@pytest.mark.skipif(
    shutil.which("semgrep") is None and shutil.which("opengrep") is None,
    reason="no SAST engine installed",
)
def test_real_sast_with_first_party_rules(repo: Path) -> None:
    write(repo, "tasks.py", "import subprocess\n\ndef go(c):\n    subprocess.run(c, shell=True)\n")
    write(repo, "safe.py", "import subprocess\n\nsubprocess.run(['ls'])\n")
    config = UserConfig(scanners=ScannersConfig(enabled=["sast"], required=["sast"]))
    first = run_audit(repo, config, resolve_app_dirs(), options=AuditOptions(scan_history=False))
    second = run_audit(repo, config, resolve_app_dirs(), options=AuditOptions(scan_history=False))
    (finding,) = first.findings
    assert finding.locations[0].path == "tasks.py"
    assert finding.verification_status is VerificationStatus.CONFIRMED
    assert [f.fingerprint for f in first.findings] == [f.fingerprint for f in second.findings]
    assert json.loads(first.model_dump_json())["schema_version"] == "report/v1"


def test_audit_includes_the_application_context(repo: Path) -> None:
    write(repo, "package.json", '{"dependencies": {"express": "5.0.1"}}\n')
    write(
        repo,
        "server.js",
        'const express = require("express");\n'
        "const app = express();\n"
        'app.post("/webhooks/payments", (req, res) => res.end());\n'
        'app.get("/health", (req, res) => res.end());\n',
    )
    report = audit(repo, FakeAdapter("sast"))
    assert report.context is not None
    assert {(r.method, r.path) for r in report.context.routes} == {
        ("POST", "/webhooks/payments"),
        ("GET", "/health"),
    }
    assert report.tools[0].name == "context"
    assert report.tools[0].status is ToolStatus.OK
    (finding,) = report.findings
    assert finding.sources[0].tool == "d3argus-context"
    assert finding.verification_status is VerificationStatus.NEEDS_REVIEW
    assert report.gate.verdict is Verdict.REVIEW_REQUIRED
    stored = json.loads(json.dumps(report.model_dump(mode="json")))
    assert stored["context"]["schema_version"] == "context/v1"


def test_context_engine_failure_does_not_stop_the_audit(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(repo, "app.py", "print('ok')\n")

    def explode(*_: object, **__: object) -> None:
        raise RuntimeError("parser bug")

    monkeypatch.setattr("d3argus.engine.audit.build_context", explode)
    report = audit(repo, FakeAdapter("sast"))
    assert report.context is None
    assert report.tools[0].status is ToolStatus.FAILED
    assert report.gate.verdict is Verdict.CONDITIONAL_PASS


def test_accepted_risks_are_visible_but_do_not_block(repo: Path) -> None:
    from d3argus.config.models import AcceptedRisk, PolicyConfig

    write(repo, "app.py", "danger()\n")
    write(repo, "other.py", "danger()\n")
    accept = AcceptedRisk(
        rule="fake-rule",
        path="app.py",
        reason="Reviewed: the call is a test double.",
        expires="2099-01-01",  # type: ignore[arg-type]
    )
    expired = accept.model_copy(update={"path": "other.py", "expires": date(2020, 1, 1)})
    config = ONLY_FAKE.model_copy(update={"policy": PolicyConfig(accepted=[accept, expired])})
    report = audit(repo, FakeAdapter("sast", [Hit("app.py", 1), Hit("other.py", 1)]), config)
    by_path = {f.locations[0].path: f for f in report.findings}
    assert by_path["app.py"].lifecycle_status is LifecycleStatus.ACCEPTED_RISK
    assert by_path["app.py"].risk_acceptance is not None
    assert by_path["app.py"].risk_acceptance.reason == "Reviewed: the call is a test double."
    assert by_path["other.py"].lifecycle_status is not LifecycleStatus.ACCEPTED_RISK  # expired
    assert report.gate.verdict is Verdict.BLOCKED  # other.py still blocks

    only_accepted = audit(repo, FakeAdapter("sast", [Hit("app.py", 1)]), config)
    assert only_accepted.gate.verdict is Verdict.CONDITIONAL_PASS


def test_repository_configuration_cannot_accept_risks() -> None:
    from pydantic import ValidationError

    from d3argus.config.models import RepoConfig

    with pytest.raises(ValidationError):
        RepoConfig.model_validate(
            {
                "policy": {
                    "accepted": [
                        {
                            "rule": "x",
                            "path": "*",
                            "reason": "trust me please",
                            "expires": "2099-01-01",
                        }
                    ]
                }
            }
        )
