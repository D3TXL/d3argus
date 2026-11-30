"""Run third-party scanners as isolated subprocesses.

Rules enforced here, never relaxed by callers:

* Argument vectors only, never a shell. The executable is resolved once, up front.
* A minimal environment: no API keys or tokens from the parent process, a private ``HOME`` and
  ``TMPDIR`` inside the audit's work directory, and only allowlisted extra variables.
* A neutral working directory, so no tool picks up configuration from the user's repository.
* A wall-clock timeout that kills the whole process group, and capped output.
* On POSIX: no core dumps, a CPU-time limit and a maximum file size.
"""

import os
import signal
import subprocess
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import IO

from d3argus.process import minimal_env

DEFAULT_MAX_OUTPUT = 256 * 1024 * 1024
STDERR_TAIL = 4096
_MAX_FILE_SIZE = 1024 * 1024 * 1024


class RunStatus(StrEnum):
    OK = "ok"
    TIMEOUT = "timeout"
    OUTPUT_TOO_LARGE = "output_too_large"
    FAILED_TO_START = "failed_to_start"


@dataclass(frozen=True)
class RunResult:
    status: RunStatus
    returncode: int | None
    stdout: bytes
    stderr_tail: str
    duration_ms: int


class _CappedReader(threading.Thread):
    def __init__(self, stream: IO[bytes], cap: int) -> None:
        super().__init__(daemon=True)
        self._stream, self._cap = stream, cap
        self.data = bytearray()
        self.exceeded = False

    def run(self) -> None:
        while chunk := self._stream.read(65536):
            if len(self.data) + len(chunk) > self._cap:
                self.exceeded = True
                continue  # keep draining so the child never blocks on a full pipe
            self.data.extend(chunk)


def _limits(cpu_seconds: int) -> None:  # pragma: no cover - runs in the child process
    import resource

    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_CPU, (cpu_seconds, cpu_seconds + 5))
    resource.setrlimit(resource.RLIMIT_FSIZE, (_MAX_FILE_SIZE, _MAX_FILE_SIZE))


def _kill(process: subprocess.Popen[bytes]) -> None:
    try:
        if os.name == "posix":
            os.killpg(process.pid, signal.SIGKILL)
        else:  # pragma: no cover - Windows
            process.kill()
    except (ProcessLookupError, PermissionError):
        pass


def run_tool(
    executable: str,
    args: Sequence[str],
    *,
    workdir: Path,
    timeout: float,
    extra_env: Mapping[str, str] | None = None,
    max_output: int = DEFAULT_MAX_OUTPUT,
) -> RunResult:
    home = workdir / "home"
    tmp = workdir / "tmp"
    for directory in (home, tmp):
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    env = minimal_env(
        {
            "HOME": str(home),
            "USERPROFILE": str(home),
            "TMPDIR": str(tmp),
            "TEMP": str(tmp),
            "TMP": str(tmp),
            "XDG_CACHE_HOME": str(home / ".cache"),
            "XDG_CONFIG_HOME": str(home / ".config"),
            "NO_COLOR": "1",
            **(extra_env or {}),
        },
    )
    started = time.monotonic()
    posix = os.name == "posix"
    try:
        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell, minimal environment
            [executable, *args],
            cwd=workdir,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=posix,
            preexec_fn=(lambda: _limits(int(timeout) + 30)) if posix else None,
            creationflags=0 if posix else getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0),
        )
    except OSError as exc:
        return RunResult(RunStatus.FAILED_TO_START, None, b"", str(exc), 0)

    if process.stdout is None or process.stderr is None:  # pragma: no cover - PIPE was requested
        raise RuntimeError("subprocess pipes were not created")
    out = _CappedReader(process.stdout, max_output)
    err = _CappedReader(process.stderr, STDERR_TAIL * 16)
    out.start()
    err.start()
    status = RunStatus.OK
    try:
        process.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill(process)
        process.wait()
        status = RunStatus.TIMEOUT
    out.join(5)
    err.join(5)
    process.stdout.close()
    process.stderr.close()
    if status is RunStatus.OK and out.exceeded:
        status = RunStatus.OUTPUT_TOO_LARGE
    duration = int((time.monotonic() - started) * 1000)
    stderr_tail = bytes(err.data[-STDERR_TAIL:]).decode("utf-8", errors="replace")
    return RunResult(status, process.returncode, bytes(out.data), stderr_tail, duration)
