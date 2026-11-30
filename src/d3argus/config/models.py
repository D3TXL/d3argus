"""Configuration schemas. Unknown keys are errors, and values are never coerced across types."""

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

MAX_PATTERNS = 256
MAX_PATTERN_LENGTH = 512


def _validate_pattern(value: str) -> str:
    if not value or len(value) > MAX_PATTERN_LENGTH:
        raise ValueError("pattern must be 1-512 characters")
    if "\x00" in value:
        raise ValueError("pattern contains a NUL byte")
    if value.startswith(("/", "\\")):
        raise ValueError("patterns are relative to the audit root and must not start with '/'")
    if ".." in value.split("/"):
        raise ValueError("patterns must not contain '..' segments")
    return value


GlobPattern = Annotated[str, AfterValidator(_validate_pattern)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)


class ScopeConfig(_Strict):
    exclude: list[GlobPattern] = Field(default_factory=list, max_length=MAX_PATTERNS)
    """Extra glob patterns to leave out. Manifests and lockfiles are still collected."""

    use_default_excludes: bool = True
    """Skip dependency, build, cache and VCS directories such as node_modules or .venv."""

    max_file_size_bytes: int = Field(default=2 * 1024 * 1024, ge=1, le=256 * 1024 * 1024)
    max_files: int = Field(default=100_000, ge=1, le=5_000_000)
    max_total_bytes: int = Field(default=1024 * 1024 * 1024, ge=1)
    max_depth: int = Field(default=64, ge=1, le=256)

    allow_hardlinks: bool = False
    """Files with more than one hard link may point outside the repository; skipped by default."""

    trust_repository_config: bool = False
    """Apply exclusions from a .d3argus.yml inside the audited repository. Off by default because
    the repository is untrusted input and exclusions could hide code from the audit."""


class UserConfig(_Strict):
    version: Literal[1] = 1
    scope: ScopeConfig = ScopeConfig()


class RepoScopeConfig(_Strict):
    exclude: list[GlobPattern] = Field(default_factory=list, max_length=MAX_PATTERNS)


class RepoConfig(_Strict):
    """What an audited repository may say about itself. It can only ask for fewer files to be
    analyzed, and only when the user opted in with ``scope.trust_repository_config``."""

    version: Literal[1] = 1
    scope: RepoScopeConfig = RepoScopeConfig()
