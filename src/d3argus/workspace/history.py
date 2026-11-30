"""A sanitized clone of the audited repository, used only for history scanning (threat T-05).

``git clone`` of a local path copies objects and refs into a fresh repository. It does not copy
the source repository's ``.git/config`` or hooks, so ``core.fsmonitor``, diff and filter drivers or
hooks planted there have no effect on the clone. System and global git configuration are
disabled for every git process d3argus starts, and old git versions with known local-clone
vulnerabilities are refused.
"""

import os
import re
import shutil
import stat
from dataclasses import dataclass
from pathlib import Path

from d3argus.process import run_probe
from d3argus.scanners.runner import RunStatus, run_tool

MIN_GIT_VERSION = (2, 45, 1)
"""2.45.1 fixed the local-clone issues CVE-2024-32004, CVE-2024-32020 and CVE-2024-32021."""

_VERSION = re.compile(r"git version (\d+)\.(\d+)\.(\d+)")


@dataclass(frozen=True)
class HistoryClone:
    path: Path | None
    note: str


def git_env() -> dict[str, str]:
    return {
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_LFS_SKIP_SMUDGE": "1",
        "GIT_ALLOW_PROTOCOL": "file",
    }


def git_version(executable: str) -> tuple[int, int, int] | None:
    probe = run_probe([executable, "--version"], extra_env=git_env())
    match = _VERSION.search(probe.first_line) if probe else None
    return (int(match[1]), int(match[2]), int(match[3])) if match else None


def sanitized_clone(root: Path, dest: Path, *, timeout: float) -> HistoryClone:
    try:
        info = (root / ".git").lstat()
    except OSError:
        return HistoryClone(None, "not a git repository; history not scanned")
    if not stat.S_ISDIR(info.st_mode):
        return HistoryClone(None, ".git is not a regular directory; history not scanned")
    git = shutil.which("git")
    if git is None:
        return HistoryClone(None, "git is not installed; history not scanned")
    version = git_version(git)
    if version is None or version < MIN_GIT_VERSION:
        found = ".".join(map(str, version)) if version else "unknown"
        return HistoryClone(
            None,
            f"git {found} is older than 2.45.1, which is unsafe for cloning untrusted repositories;"
            " history not scanned",
        )
    dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    run = run_tool(
        git,
        [
            "-c",
            f"core.hooksPath={os.devnull}",
            "clone",
            "--bare",
            "--no-hardlinks",
            "--quiet",
            "--",
            str(root),
            str(dest),
        ],
        workdir=dest.parent / "git-work",
        timeout=timeout,
        extra_env=git_env(),
    )
    if run.status is not RunStatus.OK or run.returncode != 0:
        tail = run.stderr_tail.strip().splitlines()[-1:] if run.stderr_tail else []
        return HistoryClone(None, "history clone failed" + (f": {tail[0][:200]}" if tail else ""))
    return HistoryClone(dest, "history scanned from a sanitized clone")
