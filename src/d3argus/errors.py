"""Exception hierarchy. Every error raised on purpose carries the exit code it maps to."""

from d3argus.exitcodes import ExitCode


class D3argusError(Exception):
    """Base class for expected, user-facing errors."""

    exit_code: ExitCode = ExitCode.EXECUTION_ERROR


class ConfigError(D3argusError):
    """Configuration is missing, malformed or violates the schema."""

    exit_code = ExitCode.CONFIG_ERROR


class ScopeError(D3argusError):
    """The requested audit scope is invalid or not allowed."""

    exit_code = ExitCode.CONFIG_ERROR


class UnsafeFileError(D3argusError):
    """A file could not be read safely (symlink, special file, changed during read)."""
