"""Helpers shared by adapters."""

from d3argus.scanners.base import AdapterResult, ToolStatus
from d3argus.scanners.runner import RunResult, RunStatus
from d3argus.text import safe_text


def run_failure(run: RunResult, ok_codes: tuple[int, ...]) -> AdapterResult | None:
    """Translate an unsuccessful run into a result, or return None if the run succeeded."""
    if run.status is RunStatus.TIMEOUT:
        return AdapterResult(ToolStatus.TIMEOUT, detail="timed out", duration_ms=run.duration_ms)
    if run.status is RunStatus.OUTPUT_TOO_LARGE:
        return AdapterResult(
            ToolStatus.OUTPUT_TOO_LARGE,
            detail="output exceeded the cap",
            duration_ms=run.duration_ms,
        )
    if run.status is RunStatus.FAILED_TO_START:
        return AdapterResult(
            ToolStatus.FAILED, detail=safe_text(run.stderr_tail[:300]), duration_ms=run.duration_ms
        )
    if run.returncode not in ok_codes:
        tail = safe_text(run.stderr_tail.strip().splitlines()[-1][:300]) if run.stderr_tail else ""
        return AdapterResult(
            ToolStatus.FAILED,
            detail=f"exit code {run.returncode}" + (f": {tail}" if tail else ""),
            duration_ms=run.duration_ms,
        )
    return None


def parse_error(run: RunResult, what: str) -> AdapterResult:
    return AdapterResult(ToolStatus.PARSE_ERROR, detail=what, duration_ms=run.duration_ms)
