"""Process exit codes. These are part of the public interface and documented in docs/cli.md."""

from enum import IntEnum


class ExitCode(IntEnum):
    OK = 0
    """The command succeeded. For audits: completed, nothing at or above the blocking threshold."""

    BLOCKING_FINDINGS = 1
    """The audit completed and found issues at or above the blocking threshold."""

    CONFIG_ERROR = 2
    """Invalid arguments, configuration or scope. Nothing was analyzed."""

    INCOMPLETE = 3
    """The run finished, but coverage is incomplete (limits reached, stages skipped)."""

    EXECUTION_ERROR = 4
    """Unexpected internal error."""

    INTERRUPTED = 130
    """Interrupted by the user (Ctrl-C)."""
