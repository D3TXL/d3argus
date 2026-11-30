"""The ``finding/v1`` schema.

Every scanner adapter and review role produces findings in this shape, and every report reads from
it. Text fields hold untrusted content (code, model output) and must be escaped when rendered.
See docs/architecture/finding-model.md for the reasoning behind each field.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Final, Literal, Self
from uuid import UUID

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from d3argus.relpath import validate_relpath

SCHEMA_VERSION: Final = "finding/v1"

RelPath = Annotated[str, AfterValidator(validate_relpath)]
Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
GitObjectId = Annotated[str, Field(pattern=r"^[0-9a-f]{40}([0-9a-f]{24})?$")]
ShortText = Annotated[str, Field(min_length=1, max_length=500)]
LongText = Annotated[str, Field(max_length=20_000)]
Line = Annotated[int, Field(ge=1)]


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class Confidence(StrEnum):
    """Ordinal, derived from evidence and verification. Not a probability."""

    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class VerificationStatus(StrEnum):
    CONFIRMED = "confirmed"
    PROBABLE = "probable"
    NEEDS_REVIEW = "needs_review"
    REJECTED = "rejected"
    NOT_APPLICABLE = "not_applicable"


class LifecycleStatus(StrEnum):
    NEW = "new"
    OPEN = "open"
    FIXED = "fixed"
    REINTRODUCED = "reintroduced"
    ACCEPTED_RISK = "accepted_risk"
    DISMISSED = "dismissed"


class Reachability(StrEnum):
    REACHABLE = "reachable"
    UNREACHABLE = "unreachable"
    UNKNOWN = "unknown"
    NOT_ASSESSED = "not_assessed"


class FindingKind(StrEnum):
    VULNERABILITY = "vulnerability"
    LOGIC_DEFECT = "logic_defect"
    HARDENING = "hardening"


class Category(StrEnum):
    INJECTION = "injection"
    XSS = "xss"
    SSRF = "ssrf"
    PATH_TRAVERSAL = "path_traversal"
    DESERIALIZATION = "deserialization"
    ACCESS_CONTROL = "access_control"
    TENANT_ISOLATION = "tenant_isolation"
    AUTHENTICATION = "authentication"
    SESSION_MANAGEMENT = "session_management"
    CRYPTOGRAPHY = "cryptography"
    SECRETS = "secrets"
    DATA_EXPOSURE = "data_exposure"
    SUPPLY_CHAIN = "supply_chain"
    MISCONFIGURATION = "misconfiguration"
    BUSINESS_LOGIC = "business_logic"
    INPUT_VALIDATION = "input_validation"
    ERROR_HANDLING = "error_handling"
    CONCURRENCY = "concurrency"
    PROMPT_INJECTION_SIGNAL = "prompt_injection_signal"
    OTHER = "other"


class CvssStatus(StrEnum):
    COMPUTED = "computed"
    PROVISIONAL = "provisional"
    UNAVAILABLE = "unavailable"


class Effort(StrEnum):
    TRIVIAL = "trivial"
    SMALL = "small"
    MEDIUM = "medium"
    LARGE = "large"


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, use_enum_values=False)


# --- Revision and location ---------------------------------------------------------------------


class RepositoryRevision(_Model):
    vcs: Literal["git", "none"]
    commit: GitObjectId | None = None
    ref: Annotated[str, Field(max_length=255)] | None = None
    dirty: bool | None = None
    """None when the working tree state could not be determined."""
    manifest_sha256: Sha256Hex


class Location(_Model):
    path: RelPath
    start_line: Line
    end_line: Line
    symbol: Annotated[str, Field(max_length=300)] | None = None

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_line < self.start_line:
            raise ValueError("end_line must not be before start_line")
        return self


# --- Evidence ----------------------------------------------------------------------------------


class CodeSpanEvidence(_Model):
    kind: Literal["code_span"] = "code_span"
    path: RelPath
    start_line: Line
    end_line: Line
    quote: LongText
    """Redacted before storage."""
    sha256: Sha256Hex
    """Hash of the normalized lines in the audit snapshot."""

    @model_validator(mode="after")
    def _ordered(self) -> Self:
        if self.end_line < self.start_line:
            raise ValueError("end_line must not be before start_line")
        return self


class ScannerResultEvidence(_Model):
    kind: Literal["scanner_result"] = "scanner_result"
    tool: ShortText
    tool_version: ShortText
    rule_id: ShortText
    result_sha256: Sha256Hex


class DependencyEvidence(_Model):
    kind: Literal["dependency"] = "dependency"
    ecosystem: ShortText
    package: ShortText
    version: ShortText
    manifest_path: RelPath
    advisory_id: ShortText
    advisory_source: ShortText
    database_date: datetime


class ConfigEvidence(_Model):
    kind: Literal["config"] = "config"
    path: RelPath
    key_path: ShortText


class AbsenceEvidence(_Model):
    """A control that was expected and not found. Weak on its own: it cannot confirm a finding."""

    kind: Literal["absence"] = "absence"
    control: ShortText
    searched: Annotated[list[ShortText], Field(min_length=1, max_length=100)]


Evidence = Annotated[
    CodeSpanEvidence
    | ScannerResultEvidence
    | DependencyEvidence
    | ConfigEvidence
    | AbsenceEvidence,
    Field(discriminator="kind"),
]


# --- Assessment details ------------------------------------------------------------------------


class Cvss(_Model):
    version: Literal["4.0"] = "4.0"
    vector: Annotated[str, Field(pattern=r"^CVSS:4\.0/[A-Za-z0-9:/]+$", max_length=300)] | None = (
        None
    )
    score: Annotated[float, Field(ge=0.0, le=10.0)] | None = None
    status: CvssStatus
    justification: dict[ShortText, LongText] = Field(default_factory=dict)
    """One entry per base metric, explaining why that value was chosen."""

    @model_validator(mode="after")
    def _consistent(self) -> Self:
        if self.status is CvssStatus.COMPUTED and (self.vector is None or self.score is None):
            raise ValueError("a computed CVSS score needs both a vector and a score")
        if self.status is CvssStatus.UNAVAILABLE and self.score is not None:
            raise ValueError("an unavailable CVSS score must not carry a number")
        return self


class Mitigation(_Model):
    control: ShortText
    path: RelPath | None = None
    line: Line | None = None


class Remediation(_Model):
    beginner: LongText
    professional: LongText
    suggested_diff: LongText | None = None
    """For human review only. d3argus never applies changes."""
    acceptance_criteria: list[ShortText] = Field(default_factory=list, max_length=50)
    defensive_test: LongText | None = None
    effort: Effort | None = None


# --- Provenance --------------------------------------------------------------------------------


class ScannerSource(_Model):
    type: Literal["scanner"] = "scanner"
    tool: ShortText
    version: ShortText
    rule: ShortText


class RoleSource(_Model):
    type: Literal["role"] = "role"
    role_id: Annotated[str, Field(pattern=r"^((BLUE|RED|PURPLE)-\d{2}|CISO)$")]
    provider: ShortText
    model: ShortText
    prompt_version: ShortText


Source = Annotated[ScannerSource | RoleSource, Field(discriminator="type")]


class VerificationStep(_Model):
    step: Literal["evidence_validation", "independent_review", "deduplication", "adjudication"]
    result: ShortText
    at: datetime
    provider: ShortText | None = None
    model: ShortText | None = None
    reason: LongText | None = None


class RiskAcceptance(_Model):
    reason: LongText
    accepted_by: ShortText
    accepted_at: datetime
    scope: ShortText
    expires_at: datetime | None = None

    @model_validator(mode="after")
    def _expiry_after_acceptance(self) -> Self:
        if self.expires_at is not None and self.expires_at <= self.accepted_at:
            raise ValueError("expires_at must be after accepted_at")
        return self


class Sighting(_Model):
    scan_id: UUID
    at: datetime


# --- Finding -----------------------------------------------------------------------------------


class Finding(_Model):
    schema_version: Literal["finding/v1"] = SCHEMA_VERSION

    # Identity
    finding_id: UUID
    fingerprint: Annotated[str, Field(pattern=r"^fp1:[a-z_]+:[0-9a-f]{8,64}$")]
    scan_id: UUID
    repository_revision: RepositoryRevision
    root_cause_group: ShortText | None = None

    # Classification
    title: ShortText
    description: LongText
    category: Category
    kind: FindingKind
    cwe: list[Annotated[str, Field(pattern=r"^CWE-\d{1,5}$")]] = Field(default_factory=list)
    owasp: list[ShortText] = Field(default_factory=list)
    asvs: list[ShortText] = Field(default_factory=list)
    cve: list[Annotated[str, Field(pattern=r"^CVE-\d{4}-\d{4,}$")]] = Field(default_factory=list)

    # Assessment
    severity: Severity
    confidence: Confidence
    cvss: Cvss | None = None
    verification_status: VerificationStatus
    reachability: Reachability = Reachability.NOT_ASSESSED
    requires_dynamic_validation: bool = False

    # Evidence and location
    locations: list[Location] = Field(default_factory=list, max_length=200)
    evidence: Annotated[list[Evidence], Field(min_length=1, max_length=200)]

    # Analysis
    root_cause: LongText | None = None
    preconditions: list[ShortText] = Field(default_factory=list)
    impact: LongText | None = None
    existing_mitigations: list[Mitigation] = Field(default_factory=list)
    policy_assumptions: list[ShortText] = Field(default_factory=list)
    open_questions: list[ShortText] = Field(default_factory=list)

    # Remediation
    remediation: Remediation | None = None

    # Provenance
    sources: Annotated[list[Source], Field(min_length=1)]
    verification_history: list[VerificationStep] = Field(default_factory=list)

    # Lifecycle
    lifecycle_status: LifecycleStatus = LifecycleStatus.NEW
    first_seen: Sighting
    last_seen: Sighting
    risk_acceptance: RiskAcceptance | None = None

    @model_validator(mode="after")
    def _invariants(self) -> Self:
        if self.cve and not any(isinstance(e, DependencyEvidence) for e in self.evidence):
            raise ValueError("CVE identifiers must come from dependency advisory evidence")
        if self.verification_status is VerificationStatus.CONFIRMED and all(
            isinstance(e, AbsenceEvidence) for e in self.evidence
        ):
            raise ValueError("a finding cannot be confirmed on absence evidence alone")
        accepted = self.lifecycle_status is LifecycleStatus.ACCEPTED_RISK
        if accepted != (self.risk_acceptance is not None):
            raise ValueError("risk_acceptance is required exactly when lifecycle is accepted_risk")
        if self.last_seen.at < self.first_seen.at:
            raise ValueError("last_seen must not be before first_seen")
        return self
