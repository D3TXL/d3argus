import json
from pathlib import Path

import pytest

from d3argus.cli import app as cli
from d3argus.exitcodes import ExitCode
from tests.fakes import FakeAdapter, Hit, always_found
from tests.helpers import write


@pytest.fixture
def fake_scanners(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> FakeAdapter:
    adapter = FakeAdapter("sast")
    monkeypatch.setattr("d3argus.engine.audit.ADAPTERS", {"sast": adapter})
    monkeypatch.setattr("d3argus.engine.audit.locate", always_found)
    return adapter


@pytest.fixture
def config(tmp_path: Path) -> Path:
    return write(
        tmp_path, "config.yml", "version: 1\nscanners:\n  enabled: [sast]\n  required: [sast]\n"
    )


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = cli.main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def scan(
    capsys: pytest.CaptureFixture[str], repo: Path, config: Path, *extra: str
) -> tuple[int, str, str]:
    return run(capsys, "scan", str(repo), "--authorized", "--no-history", "-c", str(config), *extra)


def test_blocking_findings_exit_1(
    capsys: pytest.CaptureFixture[str], repo: Path, config: Path, fake_scanners: FakeAdapter
) -> None:
    write(repo, "app.py", "danger()\n")
    fake_scanners.hits = [Hit("app.py", 1)]
    code, out, err = scan(capsys, repo, config)
    assert code == ExitCode.BLOCKING_FINDINGS
    assert "BLOCKED" in out
    assert "Auditing" in err


def test_clean_audit_exits_0(
    capsys: pytest.CaptureFixture[str], repo: Path, config: Path, fake_scanners: FakeAdapter
) -> None:
    write(repo, "app.py", "ok()\n")
    code, out, _ = scan(capsys, repo, config)
    assert code == ExitCode.OK
    assert "CONDITIONAL PASS" in out


def test_insufficient_coverage_exits_3(
    capsys: pytest.CaptureFixture[str], repo: Path, config: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write(repo, "app.py", "ok()\n")
    monkeypatch.setattr("d3argus.engine.audit.ADAPTERS", {"sast": FakeAdapter("sast")})
    monkeypatch.setattr("d3argus.engine.audit.locate", lambda adapter: None)
    code, out, _ = scan(capsys, repo, config)
    assert code == ExitCode.INCOMPLETE
    assert "INSUFFICIENT COVERAGE" in out


def test_json_report_and_follow_up_commands(
    capsys: pytest.CaptureFixture[str],
    repo: Path,
    config: Path,
    fake_scanners: FakeAdapter,
    tmp_path: Path,
) -> None:
    write(repo, "app.py", "danger()\n")
    fake_scanners.hits = [Hit("app.py", 1)]
    report_file = tmp_path / "report.json"
    code, out, _ = scan(capsys, repo, config, "--format", "json", "--report-out", str(report_file))
    assert code == ExitCode.BLOCKING_FINDINGS
    report = json.loads(out)
    assert report == json.loads(report_file.read_text())
    sid = report["scan_id"]

    code, out, _ = run(capsys, "status")
    assert code == ExitCode.OK
    assert sid[:8] in out

    code, out, _ = run(capsys, "findings", sid[:8])
    assert code == ExitCode.OK
    assert "app.py:1" in out
    code, out, _ = run(capsys, "findings", sid[:8], "--format", "json")
    assert json.loads(out)[0]["fingerprint"] == report["findings"][0]["fingerprint"]

    code, out, _ = run(capsys, "report", sid)
    assert json.loads(out)["scan_id"] == sid

    assert run(capsys, "purge", sid[:8])[0] == ExitCode.OK
    code, _, err = run(capsys, "findings", sid[:8])
    assert code == ExitCode.CONFIG_ERROR
    assert "no audit" in err


def test_follow_up_commands_before_any_audit(capsys: pytest.CaptureFixture[str]) -> None:
    code, _, err = run(capsys, "status")
    assert code == ExitCode.CONFIG_ERROR
    assert "no audits yet" in err


def test_report_is_never_written_into_the_repository(
    capsys: pytest.CaptureFixture[str], repo: Path, config: Path, fake_scanners: FakeAdapter
) -> None:
    write(repo, "app.py", "ok()\n")
    code, _, _ = scan(capsys, repo, config, "--report-out", str(repo / "r.json"))
    assert code == ExitCode.CONFIG_ERROR
    assert not (repo / "r.json").exists()


def test_purge_requires_a_target(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "purge")[0] == ExitCode.CONFIG_ERROR


def test_routes_command(capsys: pytest.CaptureFixture[str], repo: Path) -> None:
    write(repo, "package.json", '{"dependencies": {"express": "5.0.1"}}\n')
    write(
        repo,
        "server.js",
        'const app = require("express")();\nconst express = require("express");\n'
        "const api = express();\n"
        'api.delete("/admin/users/:id", (req, res) => res.end());\n'
        'api.get("/me", requireAuth, (req, res) => res.end());\n',
    )
    code, out, _ = run(capsys, "routes", str(repo), "--authorized")
    assert code == 0
    assert "/admin/users/:id" in out
    assert "none found" in out
    assert "2 routes" in out

    code, out, _ = run(capsys, "routes", str(repo), "--authorized", "--unguarded", "-f", "json")
    data = json.loads(out)
    assert data["schema_version"] == "context/v1"
    assert len(data["routes"]) == 2  # JSON always carries every route

    code, out, _ = run(capsys, "routes", str(repo), "--authorized", "--unguarded")
    assert "/me" not in out.replace("/admin", "")
