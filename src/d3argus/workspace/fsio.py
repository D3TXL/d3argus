"""Low-level, race-aware file system access.

On POSIX systems every directory and file is opened relative to an already-open parent directory
with ``O_NOFOLLOW``, so a symbolic link swapped in after the initial ``lstat`` cannot redirect a
read outside the audit root. After opening, the descriptor is compared with the ``lstat`` result
(device and inode) to detect any other substitution.

Platforms without ``openat``-style APIs (Windows) use a path-based fallback that refuses links and
reparse points and performs the same identity check after opening. A narrow race window remains
there between the check and the open of intermediate directories; it is documented in the threat
model.
"""

import errno
import os
import stat
from pathlib import Path
from typing import Protocol

from d3argus.errors import UnsafeFileError

_O_CLOEXEC = getattr(os, "O_CLOEXEC", 0)
_O_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_O_NONBLOCK = getattr(os, "O_NONBLOCK", 0)
_O_DIRECTORY = getattr(os, "O_DIRECTORY", 0)
_O_BINARY = getattr(os, "O_BINARY", 0)
_O_NOINHERIT = getattr(os, "O_NOINHERIT", 0)
_REPARSE_POINT = getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400)

READ_CHUNK = 1024 * 1024


class ChangedDuringScanError(UnsafeFileError):
    """The entry was replaced between inspection and opening."""


def is_link(info: os.stat_result) -> bool:
    """True for symbolic links and, on Windows, any reparse point (junctions included)."""
    if stat.S_ISLNK(info.st_mode):
        return True
    attributes = getattr(info, "st_file_attributes", 0)
    return bool(attributes & _REPARSE_POINT)


def same_file(a: os.stat_result, b: os.stat_result) -> bool:
    if a.st_ino == 0 or b.st_ino == 0:  # some Windows file systems do not report file ids
        return stat.S_IFMT(a.st_mode) == stat.S_IFMT(b.st_mode) and a.st_size == b.st_size
    return (a.st_dev, a.st_ino) == (b.st_dev, b.st_ino)


class Backend[H](Protocol):
    def open_root(self, root: Path) -> H: ...
    def list_names(self, handle: H) -> list[str]: ...
    def lstat(self, handle: H, name: str) -> os.stat_result: ...
    def open_dir(self, handle: H, name: str, expected: os.stat_result) -> H: ...
    def open_file(self, handle: H, name: str, expected: os.stat_result) -> int: ...
    def readlink(self, handle: H, name: str) -> str: ...
    def close_dir(self, handle: H) -> None: ...


class PosixBackend:
    """Descriptor-relative access with O_NOFOLLOW (Linux, macOS, BSD)."""

    def open_root(self, root: Path) -> int:
        return os.open(root, os.O_RDONLY | _O_DIRECTORY | _O_CLOEXEC)

    def list_names(self, handle: int) -> list[str]:
        with os.scandir(handle) as entries:
            return [entry.name for entry in entries]

    def lstat(self, handle: int, name: str) -> os.stat_result:
        return os.stat(name, dir_fd=handle, follow_symlinks=False)

    def open_dir(self, handle: int, name: str, expected: os.stat_result) -> int:
        try:
            fd = os.open(name, os.O_RDONLY | _O_DIRECTORY | _O_NOFOLLOW | _O_CLOEXEC, dir_fd=handle)
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR):
                raise ChangedDuringScanError(name) from None
            raise
        if not same_file(os.fstat(fd), expected):
            os.close(fd)
            raise ChangedDuringScanError(name)
        return fd

    def open_file(self, handle: int, name: str, expected: os.stat_result) -> int:
        flags = os.O_RDONLY | _O_NOFOLLOW | _O_NONBLOCK | _O_CLOEXEC
        try:
            fd = os.open(name, flags, dir_fd=handle)
        except OSError as exc:
            if exc.errno == errno.ELOOP:
                raise ChangedDuringScanError(name) from None
            raise
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not same_file(info, expected):
            os.close(fd)
            raise ChangedDuringScanError(name)
        return fd

    def readlink(self, handle: int, name: str) -> str:
        return os.readlink(name, dir_fd=handle)

    def close_dir(self, handle: int) -> None:
        os.close(handle)


class PathBackend:
    """Fallback for platforms without descriptor-relative APIs (Windows)."""

    def open_root(self, root: Path) -> Path:
        return root

    def list_names(self, handle: Path) -> list[str]:
        with os.scandir(handle) as entries:
            return [entry.name for entry in entries]

    def lstat(self, handle: Path, name: str) -> os.stat_result:
        return os.lstat(handle / name)

    def open_dir(self, handle: Path, name: str, expected: os.stat_result) -> Path:
        path = handle / name
        info = os.lstat(path)
        if is_link(info) or not stat.S_ISDIR(info.st_mode) or not same_file(info, expected):
            raise ChangedDuringScanError(name)
        return path

    def open_file(self, handle: Path, name: str, expected: os.stat_result) -> int:
        path = handle / name
        if is_link(os.lstat(path)):
            raise ChangedDuringScanError(name)
        fd = os.open(path, os.O_RDONLY | _O_BINARY | _O_NOINHERIT)
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or not same_file(info, expected):
            os.close(fd)
            raise ChangedDuringScanError(name)
        return fd

    def readlink(self, handle: Path, name: str) -> str:
        return os.readlink(handle / name)

    def close_dir(self, handle: Path) -> None:
        return None


def _posix_supported() -> bool:
    return (
        os.name == "posix"
        and _O_NOFOLLOW != 0
        and os.open in os.supports_dir_fd
        and os.stat in os.supports_dir_fd
        and os.scandir in os.supports_fd
    )


def default_backend() -> PosixBackend | PathBackend:
    return PosixBackend() if _posix_supported() else PathBackend()


def read_small_file[H](
    backend: Backend[H],
    root: H,
    parts: list[str],
    max_bytes: int,
) -> bytes | None:
    """Read ``root/parts...`` without following links. Returns None if absent or unsafe."""
    handles: list[H] = []
    current = root
    try:
        for part in parts[:-1]:
            info = backend.lstat(current, part)
            if is_link(info) or not stat.S_ISDIR(info.st_mode):
                return None
            current = backend.open_dir(current, part, info)
            handles.append(current)
        info = backend.lstat(current, parts[-1])
        if is_link(info) or not stat.S_ISREG(info.st_mode) or info.st_size > max_bytes:
            return None
        fd = backend.open_file(current, parts[-1], info)
        try:
            return read_capped(fd, max_bytes)
        finally:
            os.close(fd)
    except (OSError, UnsafeFileError):
        return None
    finally:
        for handle in reversed(handles):
            backend.close_dir(handle)


def read_capped(fd: int, max_bytes: int) -> bytes | None:
    """Read at most ``max_bytes``; return None if the file is longer."""
    chunks: list[bytes] = []
    remaining = max_bytes + 1
    while remaining > 0:
        chunk = os.read(fd, min(READ_CHUNK, remaining))
        if not chunk:
            break
        chunks.append(chunk)
        remaining -= len(chunk)
    data = b"".join(chunks)
    return None if len(data) > max_bytes else data
