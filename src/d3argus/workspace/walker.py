"""Walk an audit root and build its snapshot manifest.

The walk never follows symbolic links, never opens special files, records every exclusion with a
reason, and stops cleanly at the configured limits. It reads file contents only to hash them.
"""

import hashlib
import os
import posixpath
import stat
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from pydantic import ValidationError

from d3argus import __version__
from d3argus.config.loader import REPO_CONFIG_NAME, format_validation_error
from d3argus.config.models import RepoConfig, ScopeConfig
from d3argus.config.yamlsafe import MAX_CONFIG_BYTES, parse_config_document
from d3argus.errors import ConfigError, UnsafeFileError
from d3argus.text import safe_text
from d3argus.workspace.defaults import (
    DEFAULT_EXCLUDED_DIRECTORIES,
    VCS_DIRECTORIES,
    is_protected,
)
from d3argus.workspace.fsio import (
    READ_CHUNK,
    Backend,
    ChangedDuringScanError,
    PosixBackend,
    default_backend,
    is_link,
    read_small_file,
)
from d3argus.workspace.gitmeta import read_revision
from d3argus.workspace.globs import GlobSet
from d3argus.workspace.manifest import (
    Exclusion,
    ExclusionReason,
    FileEntry,
    Limits,
    RepoConfigStatus,
    SnapshotManifest,
    content_digest,
)

MAX_RECORDED_EXCLUSIONS = 10_000
BINARY_SNIFF_BYTES = 8192
_MAX_LINK_TARGET = 300


class _LimitReachedError(Exception):
    pass


@dataclass
class _Walk[H]:
    backend: Backend[H]
    scope: ScopeConfig
    user_globs: GlobSet
    repo_globs: GlobSet
    files: list[FileEntry] = field(default_factory=list)
    exclusions: list[Exclusion] = field(default_factory=list)
    omitted: int = 0
    total_bytes: int = 0
    truncated: bool = False
    copy_to: Path | None = None

    # -- recording ----------------------------------------------------------------------------

    def exclude(self, path: str, reason: ExclusionReason, detail: str | None = None) -> None:
        if len(self.exclusions) < MAX_RECORDED_EXCLUSIONS:
            self.exclusions.append(Exclusion(path=path, reason=reason, detail=detail))
        else:
            self.omitted += 1

    # -- traversal ----------------------------------------------------------------------------

    def walk_dir(self, handle: H, rel_dir: str, depth: int, manifests_only: bool) -> None:
        try:
            names = sorted(self.backend.list_names(handle))
        except OSError as exc:
            self.exclude(rel_dir or ".", ExclusionReason.UNREADABLE, exc.strerror)
            return
        for name in names:
            rel = posixpath.join(rel_dir, name) if rel_dir else name
            self.visit(handle, name, rel, depth, manifests_only)

    def visit(self, handle: H, name: str, rel: str, depth: int, manifests_only: bool) -> None:
        if _has_surrogates(name):
            self.exclude(safe_text(rel), ExclusionReason.UNDECODABLE_NAME)
            return
        try:
            info = self.backend.lstat(handle, name)
        except OSError as exc:
            self.exclude(rel, ExclusionReason.UNREADABLE, exc.strerror)
            return

        if is_link(info):
            self.exclude(rel, ExclusionReason.SYMLINK, self._link_detail(handle, name, rel))
        elif stat.S_ISDIR(info.st_mode):
            self.visit_dir(handle, name, rel, info, depth, manifests_only)
        elif stat.S_ISREG(info.st_mode):
            self.visit_file(handle, name, rel, info, manifests_only)
        else:
            self.exclude(rel, ExclusionReason.SPECIAL_FILE)

    def visit_dir(
        self,
        handle: H,
        name: str,
        rel: str,
        info: os.stat_result,
        depth: int,
        manifests_only: bool,
    ) -> None:
        if name in VCS_DIRECTORIES:
            self.exclude(rel, ExclusionReason.VCS_METADATA)
            return
        if self.scope.use_default_excludes and name in DEFAULT_EXCLUDED_DIRECTORIES:
            self.exclude(rel, DEFAULT_EXCLUDED_DIRECTORIES[name])
            return
        if depth + 1 > self.scope.max_depth:
            self.exclude(rel, ExclusionReason.TOO_DEEP)
            return

        if not manifests_only:
            pattern, reason = self._glob_match(rel, directory=True)
            if pattern is not None and reason is not None:
                self.exclude(rel, reason, f"pattern {pattern!r}; manifests and lockfiles kept")
                manifests_only = True

        try:
            child = self.backend.open_dir(handle, name, info)
        except ChangedDuringScanError:
            self.exclude(rel, ExclusionReason.CHANGED_DURING_SCAN)
            return
        except OSError as exc:
            self.exclude(rel, ExclusionReason.UNREADABLE, exc.strerror)
            return
        try:
            if self._contains_git(child):
                self.exclude(rel, ExclusionReason.NESTED_REPOSITORY)
                return
            self.walk_dir(child, rel, depth + 1, manifests_only)
        finally:
            self.backend.close_dir(child)

    def visit_file(
        self,
        handle: H,
        name: str,
        rel: str,
        info: os.stat_result,
        manifests_only: bool,
    ) -> None:
        protected = is_protected(name)
        if manifests_only and not protected:
            return  # covered by the directory-level exclusion record
        if not protected:
            pattern, reason = self._glob_match(rel, directory=False)
            if pattern is not None and reason is not None:
                self.exclude(rel, reason, f"pattern {pattern!r}")
                return
        if info.st_nlink > 1 and not self.scope.allow_hardlinks:
            self.exclude(rel, ExclusionReason.HARDLINK, f"{info.st_nlink} links")
            return
        if info.st_size > self.scope.max_file_size_bytes:
            self.exclude(rel, ExclusionReason.TOO_LARGE, f"{info.st_size} bytes")
            return
        if len(self.files) >= self.scope.max_files:
            self.exclude(rel, ExclusionReason.FILE_LIMIT, "walk stopped here")
            raise _LimitReachedError
        if self.total_bytes + info.st_size > self.scope.max_total_bytes:
            self.exclude(rel, ExclusionReason.SIZE_LIMIT, "walk stopped here")
            raise _LimitReachedError

        try:
            fd = self.backend.open_file(handle, name, info)
        except ChangedDuringScanError:
            self.exclude(rel, ExclusionReason.CHANGED_DURING_SCAN)
            return
        except OSError as exc:
            self.exclude(rel, ExclusionReason.UNREADABLE, exc.strerror)
            return
        try:
            # Re-checked on the open descriptor: some platforms (Windows) under-report st_nlink
            # from lstat.
            links = os.fstat(fd).st_nlink
            if links > 1 and not self.scope.allow_hardlinks:
                self.exclude(rel, ExclusionReason.HARDLINK, f"{links} links")
                return
            try:
                sink = self._open_copy(rel)
            except FileExistsError:  # e.g. names differing only in case on the snapshot volume
                self.exclude(rel, ExclusionReason.UNREADABLE, "name collides in the snapshot")
                return
            try:
                result = self._hash(fd, sink)
            except OSError:
                self._discard_copy(rel)
                raise
            finally:
                if sink is not None:
                    os.close(sink)
        except OSError as exc:
            self.exclude(rel, ExclusionReason.UNREADABLE, exc.strerror)
            return
        finally:
            os.close(fd)

        if result is None:
            self._discard_copy(rel)
            self.exclude(rel, ExclusionReason.TOO_LARGE, "grew while being read")
            return
        digest, size, binary = result
        if binary:
            self._discard_copy(rel)
            self.exclude(rel, ExclusionReason.BINARY, f"{size} bytes")
            return
        self.files.append(FileEntry(path=rel, size=size, sha256=digest, manifest=protected))
        self.total_bytes += size

    # -- helpers ------------------------------------------------------------------------------

    def _glob_match(
        self, rel: str, *, directory: bool
    ) -> tuple[str | None, ExclusionReason | None]:
        for globs, reason in (
            (self.user_globs, ExclusionReason.USER_EXCLUDE),
            (self.repo_globs, ExclusionReason.REPOSITORY_CONFIG_EXCLUDE),
        ):
            pattern = globs.match_dir(rel) if directory else globs.match_file(rel)
            if pattern is not None:
                return pattern, reason
        return None, None

    def _contains_git(self, handle: H) -> bool:
        try:
            self.backend.lstat(handle, ".git")
        except OSError:
            return False
        return True

    def _open_copy(self, rel: str) -> int | None:
        if self.copy_to is None:
            return None
        dest = self.copy_to.joinpath(*rel.split("/"))
        dest.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        return os.open(dest, flags | getattr(os, "O_BINARY", 0), 0o600)

    def _discard_copy(self, rel: str) -> None:
        if self.copy_to is not None:
            self.copy_to.joinpath(*rel.split("/")).unlink(missing_ok=True)

    def _hash(self, fd: int, sink: int | None = None) -> tuple[str, int, bool] | None:
        limit = self.scope.max_file_size_bytes
        hasher = hashlib.sha256()
        size = 0
        binary = False
        while True:
            chunk = os.read(fd, READ_CHUNK)
            if not chunk:
                break
            if size < BINARY_SNIFF_BYTES and b"\x00" in chunk[: BINARY_SNIFF_BYTES - size]:
                binary = True
            size += len(chunk)
            if size > limit:
                return None
            hasher.update(chunk)
            if sink is not None:
                os.write(sink, chunk)
        return hasher.hexdigest(), size, binary

    def _link_detail(self, handle: H, name: str, rel: str) -> str:
        try:
            target = self.backend.readlink(handle, name)
        except OSError:
            return "target unreadable"
        joined = posixpath.normpath(
            posixpath.join(posixpath.dirname(rel), target.replace("\\", "/"))
        )
        outside = posixpath.isabs(target) or joined == ".." or joined.startswith("../")
        where = "outside the root" if outside else "inside the root"
        return f"points {where}: {safe_text(target[:_MAX_LINK_TARGET])}"


def _has_surrogates(name: str) -> bool:
    return any(0xD800 <= ord(ch) <= 0xDFFF for ch in name)


def _load_repo_config[H](
    backend: Backend[H], root: H, scope: ScopeConfig
) -> tuple[RepoConfigStatus, list[str]]:
    data = read_small_file(backend, root, [REPO_CONFIG_NAME], MAX_CONFIG_BYTES)
    if data is None:
        try:
            backend.lstat(root, REPO_CONFIG_NAME)
        except OSError:
            return RepoConfigStatus(), []
        return RepoConfigStatus(found=True, error="could not be read safely; ignored"), []
    try:
        document = parse_config_document(data, source=REPO_CONFIG_NAME)
        repo_config = RepoConfig.model_validate(document)
    except ConfigError as exc:
        return RepoConfigStatus(found=True, error=f"{exc}; ignored"), []
    except ValidationError as exc:
        return RepoConfigStatus(found=True, error=f"{format_validation_error(exc)}; ignored"), []
    excludes = list(repo_config.scope.exclude)
    applied = scope.trust_repository_config
    status = RepoConfigStatus(found=True, applied=applied, excludes=excludes)
    return status, (excludes if applied else [])


def build_manifest(
    root: Path, scope: ScopeConfig, *, copy_to: Path | None = None
) -> SnapshotManifest:
    """Walk ``root`` (already validated) and return its manifest.

    With ``copy_to``, every included file is also written there, from the same read that produced
    its hash, so the snapshot is byte-for-byte what the manifest describes.
    """
    backend = default_backend()
    if isinstance(backend, PosixBackend):
        return _build(backend, root, scope, copy_to)
    return _build(backend, root, scope, copy_to)


def _build[H](
    backend: Backend[H], root: Path, scope: ScopeConfig, copy_to: Path | None = None
) -> SnapshotManifest:
    try:
        handle = backend.open_root(root)
    except OSError as exc:
        raise UnsafeFileError(f"{root} cannot be opened ({exc.strerror})") from None
    try:
        revision = read_revision(backend, handle)
        repo_status, repo_excludes = _load_repo_config(backend, handle, scope)
        walk = _Walk(
            backend=backend,
            scope=scope,
            user_globs=GlobSet(list(scope.exclude)),
            repo_globs=GlobSet(repo_excludes),
            copy_to=copy_to,
        )
        try:
            walk.walk_dir(handle, "", 0, manifests_only=False)
        except _LimitReachedError:
            walk.truncated = True
    finally:
        backend.close_dir(handle)

    files = sorted(walk.files, key=lambda f: f.path)
    return SnapshotManifest(
        tool_version=__version__,
        created_at=datetime.now(UTC),
        root=str(root),
        revision=revision,
        limits=Limits(
            max_file_size_bytes=scope.max_file_size_bytes,
            max_files=scope.max_files,
            max_total_bytes=scope.max_total_bytes,
            max_depth=scope.max_depth,
        ),
        files=files,
        exclusions=walk.exclusions,
        exclusions_omitted=walk.omitted,
        repo_config=repo_status,
        truncated=walk.truncated,
        content_sha256=content_digest(files, revision),
    )
