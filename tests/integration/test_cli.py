import json
import os
import stat
from pathlib import Path

import pytest

from d3argus import __version__
from d3argus.appdirs import resolve_app_dirs
from d3argus.cli import app as cli
from d3argus.exitcodes import ExitCode
from d3argus.workspace.manifest import SnapshotManifest
from tests.helpers import write


def run(capsys: pytest.CaptureFixture[str], *args: str) -> tuple[int, str, str]:
    code = cli.main(list(args))
    captured = capsys.readouterr()
    return code, captured.out, captured.err


def test_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "--version") == (0, f"d3argus {__version__}\n", "")
    assert run(capsys, "version")[1] == f"d3argus {__version__}\n"


def test_help_and_usage_errors(capsys: pytest.CaptureFixture[str]) -> None:
    assert run(capsys, "--help")[0] == ExitCode.OK
    assert run(capsys, "--no-such-option")[0] == ExitCode.CONFIG_ERROR
    assert run(capsys)[0] == ExitCode.CONFIG_ERROR  # no command: help is shown


def test_doctor(capsys: pytest.CaptureFixture[str]) -> None:
    code, out, _ = run(capsys, "doctor")
    assert code == ExitCode.OK
    for check in ("Python", "File isolation", "Configuration", "git"):
        assert check in out


def test_doctor_reports_invalid_configuration(
    capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    bad = write(tmp_path, "bad.yml", "scope:\n  unknown: 1\n")
    code, out, _ = run(capsys, "doctor", "--config", str(bad))
    assert code == ExitCode.CONFIG_ERROR
    assert "scope.unknown" in out


def test_init_creates_private_configuration(capsys: pytest.CaptureFixture[str]) -> None:
    dirs = resolve_app_dirs()
    assert run(capsys, "init")[0] == ExitCode.OK
    assert dirs.config_file.is_file()
    if os.name == "posix":
        assert stat.S_IMODE(dirs.config_file.stat().st_mode) == 0o600
        assert stat.S_IMODE(dirs.data_dir.stat().st_mode) == 0o700
    dirs.config_file.write_text("version: 1\n")
    _, out, _ = run(capsys, "init")
    assert "already exists" in out
    assert dirs.config_file.read_text() == "version: 1\n"
    assert run(capsys, "init", "--force")[0] == ExitCode.OK
    assert "trust_repository_config" in dirs.config_file.read_text()


def test_scan_requires_dry_run_for_now(capsys: pytest.CaptureFixture[str], repo: Path) -> None:
    code, _, err = run(capsys, "scan", str(repo), "--authorized")
    assert code == ExitCode.CONFIG_ERROR
    assert "--dry-run" in err


def test_scan_requires_authorization_when_not_interactive(
    capsys: pytest.CaptureFixture[str], repo: Path
) -> None:
    code, out, err = run(capsys, "scan", str(repo), "--dry-run")
    assert code == ExitCode.CONFIG_ERROR
    assert "--authorized" in err
    assert out == ""


def test_scan_dry_run_text(capsys: pytest.CaptureFixture[str], repo: Path) -> None:
    write(repo, "app.py")
    write(repo, "node_modules/x/index.js")
    code, out, _ = run(capsys, "scan", str(repo), "--dry-run", "--authorized")
    assert code == ExitCode.OK
    assert "nothing was copied, stored or sent" in out
    assert "dependency directory" in out


def test_scan_dry_run_json_is_a_valid_manifest(
    capsys: pytest.CaptureFixture[str], repo: Path
) -> None:
    write(repo, "app.py", "x = 1\n")
    code, out, _ = run(capsys, "scan", str(repo), "--dry-run", "--authorized", "--format", "json")
    assert code == ExitCode.OK
    parsed = SnapshotManifest.model_validate(json.loads(out))
    assert [f.path for f in parsed.files] == ["app.py"]


def test_manifest_can_be_written_outside_the_repository(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    write(repo, "app.py")
    target = tmp_path / "manifest.json"
    args = ("scan", str(repo), "--dry-run", "--authorized", "--manifest-out", str(target))
    assert run(capsys, *args)[0] == ExitCode.OK
    SnapshotManifest.model_validate_json(target.read_text())
    if os.name == "posix":
        assert stat.S_IMODE(target.stat().st_mode) == 0o600


def test_manifest_is_never_written_into_the_audited_repository(
    capsys: pytest.CaptureFixture[str], repo: Path
) -> None:
    target = repo / "manifest.json"
    args = ("scan", str(repo), "--dry-run", "--authorized", "--manifest-out", str(target))
    code, _, err = run(capsys, *args)
    assert code == ExitCode.CONFIG_ERROR
    assert "read-only" in err
    assert not target.exists()


def test_truncated_walk_exits_incomplete(
    capsys: pytest.CaptureFixture[str], repo: Path, tmp_path: Path
) -> None:
    for i in range(3):
        write(repo, f"f{i}.py")
    config = write(tmp_path, "config.yml", "version: 1\nscope:\n  max_files: 1\n")
    args = ("scan", str(repo), "--dry-run", "--authorized", "--config", str(config))
    code, out, _ = run(capsys, *args)
    assert code == ExitCode.INCOMPLETE
    assert "Limits reached" in out


def test_untrusted_names_cannot_inject_terminal_sequences(
    capsys: pytest.CaptureFixture[str], repo: Path
) -> None:
    if os.name != "posix":
        pytest.skip("control characters are not valid in Windows file names")
    # Binary files are listed by name in the exclusion table, so these names reach the terminal.
    write(repo, "\x1b[2Jcleared.bin", b"\x00")
    write(repo, "\x1b]8;;https://evil.example\x07link.bin", b"\x00")
    write(repo, "invoice\u202egpj.bin", b"\x00")
    _, out, _ = run(capsys, "scan", str(repo), "--dry-run", "--authorized")
    # d3argus may style its own output (e.g. FORCE_COLOR in CI), so check for the hostile
    # sequences themselves rather than for any escape character.
    assert "\x1b[2J" not in out
    assert "\x1b]8;;" not in out
    assert "\x07" not in out
    assert "\u202e" not in out
    assert "\\x1b[2Jcleared.bin" in out
    assert "\\u202e" in out


def test_symlinks_leaving_the_root_are_called_out(
    capsys: pytest.CaptureFixture[str], repo: Path, outside: Path
) -> None:
    if os.name != "posix":
        pytest.skip("symlink creation needs privileges on Windows")
    (repo / "deploy_key").symlink_to(outside / "id_ed25519")
    write(repo, "app.py")
    _, out, _ = run(capsys, "scan", str(repo), "--dry-run", "--authorized")
    assert "pointing outside the audit root" in out
    assert "1 file ·" in out


def test_internal_errors_map_to_exit_code_4_without_a_traceback(
    capsys: pytest.CaptureFixture[str], repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(*_: object) -> None:
        raise RuntimeError("secret internals")

    monkeypatch.setattr(cli, "build_manifest", boom)
    code, _, err = run(capsys, "scan", str(repo), "--dry-run", "--authorized")
    assert code == ExitCode.EXECUTION_ERROR
    assert "RuntimeError" in err
    assert "secret internals" not in err
    assert "Traceback" not in err


def test_interrupt_maps_to_130(
    capsys: pytest.CaptureFixture[str], repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def interrupted(*_: object) -> None:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "build_manifest", interrupted)
    assert run(capsys, "scan", str(repo), "--dry-run", "--authorized")[0] == ExitCode.INTERRUPTED
