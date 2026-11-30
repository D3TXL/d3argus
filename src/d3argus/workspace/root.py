"""Validation of the audit root chosen by the user."""

from pathlib import Path

from d3argus.errors import ScopeError


def validate_root(path: Path, *, home: Path | None = None) -> Path:
    """Return the canonical audit root, or raise :class:`ScopeError`.

    The root must be an existing directory. The file system root, the user's home directory and
    any directory containing the home directory are refused, because auditing them would sweep
    up credentials and unrelated personal data.
    """
    try:
        resolved = path.expanduser().resolve(strict=True)
    except (FileNotFoundError, NotADirectoryError):
        raise ScopeError(f"{path} does not exist") from None
    except OSError as exc:
        raise ScopeError(f"{path} cannot be accessed ({exc.strerror})") from None
    if not resolved.is_dir():
        raise ScopeError(f"{path} is not a directory")
    if resolved == Path(resolved.anchor):
        raise ScopeError("refusing to audit the root of the file system")
    home_dir = (home or Path.home()).resolve()
    if resolved == home_dir or home_dir.is_relative_to(resolved):
        raise ScopeError(
            "refusing to audit your home directory or a directory that contains it; "
            "point d3argus at a project directory instead",
        )
    return resolved
