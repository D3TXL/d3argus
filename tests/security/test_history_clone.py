"""T-05: repository-controlled git configuration must never execute during history scanning."""

import shutil
import subprocess
from pathlib import Path

import pytest

from d3argus.workspace.history import MIN_GIT_VERSION, git_env, git_version, sanitized_clone

GIT = shutil.which("git")
pytestmark = pytest.mark.skipif(
    GIT is None or (git_version(GIT) or (0, 0, 0)) < MIN_GIT_VERSION,
    reason="needs git >= 2.45.1",
)


def git(repo: Path, *args: str) -> None:
    subprocess.run(  # noqa: S603 - test setup on a repository the test created
        [
            GIT or "git",
            "-C",
            str(repo),
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@example.invalid",
            *args,
        ],
        check=True,
        capture_output=True,
        env={**git_env(), "PATH": "/usr/bin:/bin:/usr/local/bin"},
    )


@pytest.fixture
def trapped_repo(tmp_path: Path) -> tuple[Path, Path]:
    """A repository whose .git/config and hooks try to run commands."""
    repo, marker = tmp_path / "trapped", tmp_path / "PWNED"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "a.txt").write_text("hello\n")
    (repo / ".gitattributes").write_text("*.txt diff=evil filter=evil\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "init")
    payload = f"touch {marker}"
    with (repo / ".git" / "config").open("a") as config:
        config.write(
            f'[core]\n\tfsmonitor = "{payload}"\n'
            f'[diff "evil"]\n\ttextconv = "{payload};"\n\tcommand = "{payload};"\n'
            f'[filter "evil"]\n\tsmudge = "{payload};"\n\tclean = "{payload};"\n',
        )
    for hook in ("post-checkout", "pre-auto-gc", "post-merge", "reference-transaction"):
        path = repo / ".git" / "hooks" / hook
        path.write_text(f"#!/bin/sh\n{payload}\n")
        path.chmod(0o755)
    return repo, marker


@pytest.mark.posix_only
def test_sanitized_clone_runs_no_repository_commands(
    trapped_repo: tuple[Path, Path], tmp_path: Path
) -> None:
    repo, marker = trapped_repo
    clone = sanitized_clone(repo, tmp_path / "audit" / "history.git", timeout=60)
    assert clone.path is not None, clone.note
    assert not marker.exists()
    config = (clone.path / "config").read_text()
    assert "fsmonitor" not in config
    assert "evil" not in config
    hooks = clone.path / "hooks"
    assert not any(p.name == "post-checkout" for p in hooks.iterdir()) if hooks.exists() else True


@pytest.mark.posix_only
@pytest.mark.skipif(shutil.which("gitleaks") is None, reason="gitleaks not installed")
def test_history_scan_of_the_clone_runs_no_repository_commands(
    trapped_repo: tuple[Path, Path], tmp_path: Path
) -> None:
    repo, marker = trapped_repo
    clone = sanitized_clone(repo, tmp_path / "audit" / "history.git", timeout=60)
    assert clone.path is not None
    subprocess.run(  # noqa: S603 - fixed argv on a clone the test created
        [
            shutil.which("gitleaks") or "gitleaks",
            "git",
            "--no-banner",
            "--exit-code",
            "0",
            str(clone.path),
        ],
        check=True,
        capture_output=True,
        env={**git_env(), "PATH": "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"},
    )
    assert not marker.exists()


def test_non_repositories_and_git_files_are_skipped(tmp_path: Path) -> None:
    plain = tmp_path / "plain"
    plain.mkdir()
    assert sanitized_clone(plain, tmp_path / "c1", timeout=10).path is None
    worktree = tmp_path / "worktree"
    worktree.mkdir()
    (worktree / ".git").write_text("gitdir: /elsewhere\n")
    result = sanitized_clone(worktree, tmp_path / "c2", timeout=10)
    assert result.path is None
    assert "not a regular directory" in result.note
