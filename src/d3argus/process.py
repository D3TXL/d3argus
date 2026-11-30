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
    with tempfile.TemporaryDirectory(prefix="d3argus-probe-") as neutral_cwd:
        try:
            completed = subprocess.run(  # noqa: S603 - fixed argv, no shell, minimal environment
                [executable, *argv[1:]],
                cwd=neutral_cwd,
                env=minimal_env(extra_env),
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except (OSError, subprocess.TimeoutExpired):
            return ProbeResult(executable, -1, "")
    output = (completed.stdout or completed.stderr)[:max_output]
    text = output.decode("utf-8", errors="replace").strip()
    first_line = text.splitlines()[0] if text else ""
    return ProbeResult(executable, completed.returncode, first_line)
