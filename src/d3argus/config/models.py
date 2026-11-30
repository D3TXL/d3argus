"""Configuration schemas. Unknown keys are errors, and values are never coerced across types."""

from datetime import date
from typing import Annotated, Literal, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from d3argus.schemas.finding import Severity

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


ScannerName = Literal["gitleaks", "osv-scanner", "sast", "trivy"]
ALL_SCANNERS: list[ScannerName] = ["gitleaks", "osv-scanner", "sast", "trivy"]


def _all_scanners() -> list[ScannerName]:
    return list(ALL_SCANNERS)


def _required_scanners() -> list[ScannerName]:
    return ["gitleaks", "osv-scanner", "sast"]


class ScannersConfig(_Strict):
    enabled: list[ScannerName] = Field(default_factory=_all_scanners)
    required: list[ScannerName] = Field(default_factory=_required_scanners)
    """A required scanner that is missing or fails makes the verdict INSUFFICIENT COVERAGE."""

    timeout_seconds: int = Field(default=600, ge=10, le=7200)
    scan_history: bool = True
    """Scan git history for secrets, from a sanitized clone."""

    update_advisories: bool = False
    """Allow downloading advisory databases during audits. Off: only local databases are used."""

    @model_validator(mode="after")
    def _required_enabled(self) -> Self:
        missing = sorted(set(self.required) - set(self.enabled))
        if missing:
            raise ValueError(f"required scanners must also be enabled: {', '.join(missing)}")
        return self


class AcceptedRisk(_Strict):
    """A reviewed finding the release gate should no longer act on, until it expires.

    Matched by scanner rule and path, not by fingerprint: secret fingerprints use a key that is
    different on every installation, so they cannot be written into a shared configuration."""

    rule: str = Field(min_length=1, max_length=200)
    """The scanner rule, as shown in a finding's source (for example ``private-key``)."""
    path: GlobPattern
    reason: str = Field(min_length=10, max_length=1000)
    expires: date = Field(strict=False)
    """Required: an acceptance has to be looked at again."""


class PolicyConfig(_Strict):
    block_threshold: Severity = Field(default=Severity.HIGH, strict=False)
    review_threshold: Severity = Field(default=Severity.HIGH, strict=False)
    accepted: list[AcceptedRisk] = Field(default_factory=list, max_length=200)
    """Only from user configuration. In-repository configuration can never accept a risk."""


class RetentionConfig(_Strict):
    keep_snapshots: bool = False
    """Keep the copy of the audited files after an audit. Off by default: the copy can contain
    the same secrets as your repository."""


class UserConfig(_Strict):
    version: Literal[1] = 1
    scope: ScopeConfig = ScopeConfig()
    scanners: ScannersConfig = ScannersConfig()
    policy: PolicyConfig = PolicyConfig()
    retention: RetentionConfig = RetentionConfig()


class RepoScopeConfig(_Strict):
    exclude: list[GlobPattern] = Field(default_factory=list, max_length=MAX_PATTERNS)


class RepoConfig(_Strict):
    """What an audited repository may say about itself. It can only ask for fewer files to be
    analyzed, and only when the user opted in with ``scope.trust_repository_config``."""

    version: Literal[1] = 1
    scope: RepoScopeConfig = RepoScopeConfig()
