"""Adapters parse recorded-shape tool output; nothing here runs a real scanner."""

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from d3argus.config.models import ScopeConfig
from d3argus.redaction.secrets import Redactor, SecretFingerprinter
from d3argus.scanners.base import ScanContext, ToolStatus
from d3argus.scanners.gitleaks import GitleaksAdapter
from d3argus.scanners.osv import OsvAdapter, severity_from_score
from d3argus.scanners.runner import RunResult, RunStatus
from d3argus.scanners.sast import SastAdapter
from d3argus.scanners.trivy import TrivyAdapter
from d3argus.schemas.finding import (
    CodeSpanEvidence,
    DependencyEvidence,
    Severity,
    VerificationStatus,
)
from d3argus.workspace.walker import build_manifest
from tests.helpers import write

SECRET = "ghp_" + "k3Jd9Qw2Lm5Xz8Vb1Nc4Rt7Yh0Ua6Ps3Df9G"


def make_ctx(tmp_path: Path, files: dict[str, str]) -> ScanContext:
    tree = tmp_path / "tree"
    tree.mkdir()
    for rel, content in files.items():
        write(tree, rel, content)
    manifest = build_manifest(tree, ScopeConfig())
    from d3argus.engine.audit import _revision

    return ScanContext(
        scan_id=uuid4(),
        tree=tree,
        workdir=tmp_path / "work",
        manifest=manifest,
        revision=_revision(manifest),
        timeout=30,
        fingerprinter=SecretFingerprinter(b"k" * 32),
        redactor=Redactor(),
        advisory_cache=tmp_path / "cache",
        update_advisories=False,
        now=datetime(2026, 11, 30, tzinfo=UTC),
    )


def fake_run(monkeypatch: pytest.MonkeyPatch, module: str, payload: Any, code: int = 0) -> None:
    def run(*_: Any, **__: Any) -> RunResult:
        return RunResult(RunStatus.OK, code, json.dumps(payload).encode(), "", 5)

    monkeypatch.setattr(f"d3argus.scanners.{module}.run_tool", run)


def test_gitleaks_findings_are_redacted_everywhere(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = make_ctx(tmp_path, {"lib/config.py": f'TOKEN = "{SECRET}"\n'})
    fake_run(
        monkeypatch,
        "gitleaks",
        [
            {
                "RuleID": "github-pat",
                "Secret": SECRET,
                "Match": SECRET,
                "StartLine": 1,
                "EndLine": 1,
                "File": str(ctx.tree / "lib" / "config.py"),
                "Commit": "",
            }
        ],
    )
    result = GitleaksAdapter().scan(ctx, "gitleaks", "8.30.1")
    assert result.status is ToolStatus.OK
    (finding,) = result.findings
    assert SECRET not in finding.model_dump_json()
    span = finding.evidence[0]
    assert isinstance(span, CodeSpanEvidence)
    assert "ghp_…" in span.quote
    assert finding.verification_status is VerificationStatus.CONFIRMED


def test_gitleaks_generic_rule_is_only_probable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    value = "abcdef01" + "23456789abcdef"  # split so secret scanners do not flag this test
    ctx = make_ctx(tmp_path, {"a.py": f'key = "{value}"\n'})
    fake_run(
        monkeypatch,
        "gitleaks",
        [
            {
                "RuleID": "generic-api-key",
                "Secret": value,
                "StartLine": 1,
                "EndLine": 1,
                "File": str(ctx.tree / "a.py"),
            }
        ],
    )
    (finding,) = GitleaksAdapter().scan(ctx, "gitleaks", "8").findings
    assert finding.verification_status is VerificationStatus.PROBABLE


@pytest.mark.parametrize("hostile", ["/etc/passwd", "../../outside/key", "a/../../b", ""])
def test_paths_outside_the_snapshot_are_ignored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, hostile: str
) -> None:
    ctx = make_ctx(tmp_path, {"a.py": "x = 1\n"})
    fake_run(
        monkeypatch,
        "gitleaks",
        [{"RuleID": "r", "Secret": "s" * 10, "StartLine": 1, "File": hostile}],
    )
    result = GitleaksAdapter().scan(ctx, "gitleaks", "8")
    assert result.findings == []
    assert result.notes


def test_tool_failure_is_never_reported_as_clean(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = make_ctx(tmp_path, {"a.py": "x = 1\n"})
    monkeypatch.setattr(
        "d3argus.scanners.gitleaks.run_tool",
        lambda *a, **k: RunResult(RunStatus.TIMEOUT, None, b"", "", 9),
    )
    assert GitleaksAdapter().scan(ctx, "gitleaks", "8").status is ToolStatus.TIMEOUT
    monkeypatch.setattr(
        "d3argus.scanners.gitleaks.run_tool",
        lambda *a, **k: RunResult(RunStatus.OK, 2, b"", "fatal: boom", 9),
    )
    result = GitleaksAdapter().scan(ctx, "gitleaks", "8")
    assert result.status is ToolStatus.FAILED
    assert "boom" in (result.detail or "")
    monkeypatch.setattr(
        "d3argus.scanners.gitleaks.run_tool",
        lambda *a, **k: RunResult(RunStatus.OK, 0, b"{not json", "", 9),
    )
    assert GitleaksAdapter().scan(ctx, "gitleaks", "8").status is ToolStatus.PARSE_ERROR


def test_osv_groups_become_dependency_findings(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = make_ctx(tmp_path, {"package-lock.json": "{}"})
    (ctx.advisory_cache / "osv-scanner" / "npm").mkdir(parents=True)
    (ctx.advisory_cache / "osv-scanner" / "npm" / "all.zip").write_bytes(b"zip")
    fake_run(
        monkeypatch,
        "osv",
        {
            "results": [
                {
                    "source": {"path": str(ctx.tree / "package-lock.json"), "type": "lockfile"},
                    "packages": [
                        {
                            "package": {"name": "lodash", "version": "4.17.15", "ecosystem": "npm"},
                            "groups": [
                                {
                                    "ids": ["GHSA-35jh-r3h4-6jhm"],
                                    "aliases": ["CVE-2021-23337"],
                                    "max_severity": "7.2",
                                }
                            ],
                            "vulnerabilities": [
                                {
                                    "id": "GHSA-35jh-r3h4-6jhm",
                                    "summary": "Command Injection",
                                    "database_specific": {"cwe_ids": ["CWE-77"]},
                                }
                            ],
                        }
                    ],
                }
            ]
        },
        code=1,
    )
    (finding,) = OsvAdapter().scan(ctx, "osv-scanner", "2.4.0").findings
    assert finding.severity is Severity.HIGH
    assert finding.cve == ["CVE-2021-23337"]
    assert finding.cwe == ["CWE-77"]
    evidence = finding.evidence[0]
    assert isinstance(evidence, DependencyEvidence)
    assert evidence.manifest_path == "package-lock.json"


def test_osv_without_a_local_database_explains_how_to_get_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = make_ctx(tmp_path, {"package-lock.json": "{}"})
    monkeypatch.setattr(
        "d3argus.scanners.osv.run_tool",
        lambda *a, **k: RunResult(RunStatus.OK, 127, b"", "unable to fetch OSV database", 3),
    )
    result = OsvAdapter().scan(ctx, "osv-scanner", "2.4.0")
    assert result.status is ToolStatus.FAILED
    assert "--update-advisories" in (result.detail or "")


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        ("9.8", Severity.CRITICAL),
        ("7.0", Severity.HIGH),
        ("5.3", Severity.MEDIUM),
        ("2.0", Severity.LOW),
        ("0", Severity.INFO),
        ("n/a", None),
        (None, None),
    ],
)
def test_cvss_score_to_severity(score: str | None, expected: Severity | None) -> None:
    assert severity_from_score(score) is expected


def test_sast_results_use_rule_metadata_and_snapshot_lines(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    ctx = make_ctx(tmp_path, {"run.py": "import subprocess\n\nsubprocess.run(c, shell=True)\n"})
    fake_run(
        monkeypatch,
        "sast",
        {
            "results": [
                {
                    "check_id": "rules.python.d3a-python-subprocess-shell-true",
                    "path": str(ctx.tree / "run.py"),
                    "start": {"line": 3},
                    "end": {"line": 3},
                    "extra": {
                        "message": "msg",
                        "severity": "ERROR",
                        "lines": "requires login",
                        "metadata": {
                            "title": "Shell",
                            "category": "injection",
                            "precision": "high",
                            "cwe": ["CWE-78"],
                            "owasp": ["A03:2021"],
                            "remediation": {"beginner": "b", "professional": "p"},
                        },
                    },
                },
                {"check_id": "someone-elses-rule", "path": "run.py", "start": {"line": 1}},
            ],
            "errors": [],
        },
    )
    result = SastAdapter().scan(ctx, "/usr/bin/semgrep", "1.168.0")
    (finding,) = result.findings
    span = finding.evidence[0]
    assert isinstance(span, CodeSpanEvidence)
    assert span.quote == "subprocess.run(c, shell=True)"
    assert finding.cwe == ["CWE-78"]
    assert finding.verification_status is VerificationStatus.CONFIRMED
    assert result.notes  # the unknown rule was reported, not silently dropped


def test_trivy_failures_only(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    ctx = make_ctx(tmp_path, {"Dockerfile": "FROM node:latest\n"})
    fake_run(
        monkeypatch,
        "trivy",
        {
            "Results": [
                {
                    "Target": "Dockerfile",
                    "Misconfigurations": [
                        {
                            "ID": "DS-0001",
                            "Title": "':latest' tag used",
                            "Severity": "MEDIUM",
                            "Status": "FAIL",
                            "CauseMetadata": {"StartLine": 1, "EndLine": 1},
                        },
                        {"ID": "DS-0005", "Title": "ok", "Severity": "LOW", "Status": "PASS"},
                    ],
                }
            ]
        },
    )
    (finding,) = TrivyAdapter().scan(ctx, "trivy", "0.60").findings
    assert finding.severity is Severity.MEDIUM
    assert finding.locations[0].start_line == 1
