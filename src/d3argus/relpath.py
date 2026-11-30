"""Validation of repository-relative paths.

Every path stored in a manifest or a finding is a POSIX-style path relative to the audit root.
Paths that arrive from anywhere else (scanner output, model output, configuration) must pass
:func:`validate_relpath` before they are used.
"""

import re

MAX_RELPATH_LENGTH = 4096

_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")


def validate_relpath(value: str) -> str:
    """Return ``value`` unchanged if it is a safe relative path, otherwise raise ``ValueError``.

    Rejected: empty strings, NUL bytes, absolute paths (POSIX, Windows drive or UNC), empty
    segments, and ``.`` or ``..`` segments.
    """
    if not value:
        raise ValueError("path is empty")
    if len(value) > MAX_RELPATH_LENGTH:
        raise ValueError("path is too long")
    if "\x00" in value:
        raise ValueError("path contains a NUL byte")
    if value.startswith(("/", "\\")) or _WINDOWS_DRIVE.match(value):
        raise ValueError("path must be relative")
    for segment in value.split("/"):
        if segment in ("", ".", ".."):
            raise ValueError("path contains an empty, '.' or '..' segment")
    return value
