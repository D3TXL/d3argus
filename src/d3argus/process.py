"""Run fixed, harmless probe commands such as ``git --version``.

This is not the scanner runner (that arrives with the scanner adapters). It only exists so that
``d3argus doctor`` can report tool versions without a shell, without inheriting secrets from the
environment, and without running inside any repository.
"""

import os
import shutil
import subprocess
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

_WINDOWS_ENV_KEEP = ("SYSTEMROOT", "PATHEXT", "TEMP", "TMP", "COMSPEC")


@dataclass(frozen=True)
class ProbeResult:
    executable: str
    returncode: int
    first_line: str


def minimal_env(extra: Mapping[str, str] | None = None) -> dict[str, str]:
    env = {"PATH": os.environ.get("PATH", ""), "LC_ALL": "C", "LANG": "C"}
    if os.name == "nt":
        for key in _WINDOWS_ENV_KEEP:
            value = os.environ.get(key)
            if value:
                env[key] = value
    if extra:
        env.update(extra)
    return env


@dataclass(frozen=True)
class Captured:
    returncode: int
    stdout: str
    stderr: str


def run_fixed(
    executable: str,
    args: Sequence[str],
    *,
    timeout: float = 10.0,
    max_output: int = 1024 * 1024,
    extra_env: Mapping[str, str] | None = None,
) -> Captured:
    """Run a known local tool with fixed arguments: no shell, a minimal environment, an empty
    working directory and no standard input. A tool that cannot start or times out returns
    ``returncode`` -1. Never used on code from an audited repository."""
    with tempfile.TemporaryDirectory(prefix="d3argus-probe-") as neutral_cwd:
        try:
            completed = subprocess.run(  # noqa: S603 - fixed argv, no shell, minimal environment
                [executable, *args],
                cwd=neutral_cwd,
                env=minimal_env(extra_env),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return Captured(-1, "", "")
    return Captured(
        completed.returncode,
        completed.stdout[:max_output].decode("utf-8", errors="replace"),
        completed.stderr[:max_output].decode("utf-8", errors="replace"),
    )


def run_probe(
    argv: Sequence[str],
    *,
    timeout: float = 10.0,
    max_output: int = 16 * 1024,
    extra_env: Mapping[str, str] | None = None,
) -> ProbeResult | None:
    """Run ``argv`` and return its first output line, or ``None`` if the tool is not installed."""
    executable = shutil.which(argv[0])
    if executable is None:
        return None
    captured = run_fixed(
        executable, argv[1:], timeout=timeout, max_output=max_output, extra_env=extra_env
    )
    text = (captured.stdout or captured.stderr).strip()
    first_line = text.splitlines()[0] if text else ""
    return ProbeResult(executable, captured.returncode, first_line)
