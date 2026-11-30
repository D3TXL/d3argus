import json
import sys
from pathlib import Path

import pytest

from d3argus.scanners.runner import RunStatus, run_tool

PY = sys.executable


def test_arguments_are_never_interpreted_by_a_shell(tmp_path: Path) -> None:
    marker = tmp_path / "pwned"
    run = run_tool(
        PY,
        ["-c", "import sys; print(sys.argv[1])", f"; touch {marker}"],
        workdir=tmp_path / "w",
        timeout=30,
    )
    assert run.status is RunStatus.OK
    assert run.stdout.decode().strip() == f"; touch {marker}"
    assert not marker.exists()


def test_parent_secrets_are_not_inherited(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-leak")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "also-secret")
    run = run_tool(
        PY,
        ["-c", "import os, json; print(json.dumps(dict(os.environ)))"],
        workdir=tmp_path / "w",
        timeout=30,
    )
    env = json.loads(run.stdout)
    assert "ANTHROPIC_API_KEY" not in env
    assert "AWS_SECRET_ACCESS_KEY" not in env
    assert b"should-not-leak" not in run.stdout
    assert b"also-secret" not in run.stdout
    assert Path(env["HOME"]) == tmp_path / "w" / "home"


def test_working_directory_is_private_and_neutral(tmp_path: Path) -> None:
    run = run_tool(PY, ["-c", "import os; print(os.getcwd())"], workdir=tmp_path / "w", timeout=30)
    assert Path(run.stdout.decode().strip()).resolve() == (tmp_path / "w").resolve()


def test_timeouts_kill_the_process(tmp_path: Path) -> None:
    run = run_tool(PY, ["-c", "import time; time.sleep(60)"], workdir=tmp_path / "w", timeout=1)
    assert run.status is RunStatus.TIMEOUT
    assert run.duration_ms < 30_000


def test_output_is_capped(tmp_path: Path) -> None:
    run = run_tool(
        PY,
        ["-c", "import sys; sys.stdout.write('x' * 200000)"],
        workdir=tmp_path / "w",
        timeout=30,
        max_output=1000,
    )
    assert run.status is RunStatus.OUTPUT_TOO_LARGE
    assert len(run.stdout) <= 1000


def test_exit_codes_and_stderr_are_reported(tmp_path: Path) -> None:
    run = run_tool(
        PY,
        ["-c", "import sys; sys.stderr.write('bad thing'); sys.exit(3)"],
        workdir=tmp_path / "w",
        timeout=30,
    )
    assert run.returncode == 3
    assert "bad thing" in run.stderr_tail


def test_missing_executable_fails_cleanly(tmp_path: Path) -> None:
    run = run_tool(str(tmp_path / "nope"), [], workdir=tmp_path / "w", timeout=5)
    assert run.status is RunStatus.FAILED_TO_START
