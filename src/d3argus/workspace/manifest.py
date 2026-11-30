"""The snapshot manifest: exactly which files an audit covers, and which it does not, and why."""

import hashlib
import json
from datetime import datetime
from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ExclusionReason(StrEnum):
    # Intentional: outside the scope of a source audit.
    VCS_METADATA = "vcs_metadata"
    DEPENDENCY_DIR = "dependency_directory"
    BUILD_OUTPUT = "build_output"
    CACHE_DIR = "cache_directory"
    NESTED_REPOSITORY = "nested_repository"
    USER_EXCLUDE = "user_exclude"
    REPOSITORY_CONFIG_EXCLUDE = "repository_config_exclude"
    SYMLINK = "symlink"
    SPECIAL_FILE = "special_file"
    BINARY = "binary"
    # Coverage gaps: content that should have been analyzed but was not.
    HARDLINK = "hardlink"
    TOO_LARGE = "too_large"
    UNREADABLE = "unreadable"
    UNDECODABLE_NAME = "undecodable_name"
    TOO_DEEP = "too_deep"
    FILE_LIMIT = "file_limit"
    SIZE_LIMIT = "total_size_limit"
    CHANGED_DURING_SCAN = "changed_during_scan"


COVERAGE_GAPS = frozenset(
    {
        ExclusionReason.HARDLINK,
        ExclusionReason.TOO_LARGE,
        ExclusionReason.UNREADABLE,
        ExclusionReason.UNDECODABLE_NAME,
        ExclusionReason.TOO_DEEP,
        ExclusionReason.FILE_LIMIT,
        ExclusionReason.SIZE_LIMIT,
        ExclusionReason.CHANGED_DURING_SCAN,
    },
)

REASON_LABELS: dict[ExclusionReason, str] = {
    ExclusionReason.VCS_METADATA: "version control metadata",
    ExclusionReason.DEPENDENCY_DIR: "dependency directory",
    ExclusionReason.BUILD_OUTPUT: "build output",
    ExclusionReason.CACHE_DIR: "cache directory",
    ExclusionReason.NESTED_REPOSITORY: "nested repository (not followed)",
    ExclusionReason.USER_EXCLUDE: "excluded by your configuration",
    ExclusionReason.REPOSITORY_CONFIG_EXCLUDE: "excluded by repository configuration",
    ExclusionReason.SYMLINK: "symbolic link (not followed)",
    ExclusionReason.SPECIAL_FILE: "special file (FIFO, socket, device)",
    ExclusionReason.BINARY: "binary file",
    ExclusionReason.HARDLINK: "hard link (may point outside the root)",
    ExclusionReason.TOO_LARGE: "larger than max_file_size_bytes",
    ExclusionReason.UNREADABLE: "unreadable",
    ExclusionReason.UNDECODABLE_NAME: "file name is not valid UTF-8",
    ExclusionReason.TOO_DEEP: "deeper than max_depth",
    ExclusionReason.FILE_LIMIT: "max_files reached",
    ExclusionReason.SIZE_LIMIT: "max_total_bytes reached",
    ExclusionReason.CHANGED_DURING_SCAN: "changed while being read",
}


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class FileEntry(_Model):
    path: str
    size: int = Field(ge=0)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    manifest: bool = False
    """True for manifests and lockfiles (package.json, uv.lock, Dockerfile, ...)."""


class Exclusion(_Model):
    path: str
    reason: ExclusionReason
    detail: str | None = None

    @property
    def is_coverage_gap(self) -> bool:
        return self.reason in COVERAGE_GAPS


class Revision(_Model):
    vcs: Literal["git", "none"]
    commit: str | None = None
    ref: str | None = None
    dirty: bool | None = None
    note: str | None = None


class RepoConfigStatus(_Model):
    found: bool = False
    applied: bool = False
    excludes: list[str] = Field(default_factory=list)
    error: str | None = None


class Limits(_Model):
    max_file_size_bytes: int
    max_files: int
    max_total_bytes: int
    max_depth: int


class SnapshotManifest(_Model):
    schema_version: Literal["manifest/v1"] = "manifest/v1"
    tool_version: str
    created_at: datetime
    root: str
    revision: Revision
    limits: Limits
    files: list[FileEntry]
    exclusions: list[Exclusion]
    exclusions_omitted: int = Field(ge=0)
    """Exclusions beyond the recording cap; counted but not listed."""
    repo_config: RepoConfigStatus
    truncated: bool
    """True when a file-count or size limit stopped the walk early."""
    content_sha256: str

    @property
    def bytes_included(self) -> int:
        return sum(f.size for f in self.files)

    @property
    def coverage_gaps(self) -> list[Exclusion]:
        return [e for e in self.exclusions if e.is_coverage_gap]


def content_digest(files: list[FileEntry], revision: Revision) -> str:
    """Hash that identifies exactly what was covered: every path, size and content hash."""
    payload = {
        "commit": revision.commit,
        "files": [[f.path, f.size, f.sha256] for f in files],
    }
    canonical = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(canonical.encode("utf-8", "surrogatepass")).hexdigest()
