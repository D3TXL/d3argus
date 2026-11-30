"""Shared types for scanner adapters.

Adapters turn a tool's raw output into ``finding/v1`` findings. They never trust that output:
every path a tool reports is re-validated against the snapshot before use (threat T-04), code
evidence is read from the snapshot rather than from the tool, and all text is redacted.
"""

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from pathlib import Path
from typing import Any, Protocol
from uuid import UUID, uuid4

from pydantic import BaseModel, ConfigDict, Field

from d3argus.redaction.secrets import Redactor, SecretFingerprinter
from d3argus.relpath import validate_relpath
from d3argus.schemas.finding import (
    Category,
    CodeSpanEvidence,
    Confidence,
    Evidence,
    Finding,
    FindingKind,
    Location,
    Reachability,
    Remediation,
    RepositoryRevision,
    Severity,
    Sighting,
    Source,
    VerificationStatus,
)
from d3argus.workspace.manifest import SnapshotManifest

MAX_EVIDENCE_LINES = 12
MAX_QUOTE_CHARS = 2000


class ToolStatus(StrEnum):
    OK = "ok"
    FAILED = "failed"
    TIMEOUT = "timeout"
    MISSING = "missing"
    SKIPPED = "skipped"
    OUTPUT_TOO_LARGE = "output_too_large"
    PARSE_ERROR = "parse_error"


class ToolRun(BaseModel):
    """What happened when one scanner ran. A failure is never reported as "no findings"."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    required: bool
    status: ToolStatus
    executable: str | None = None
    version: str | None = None
    duration_ms: int = Field(default=0, ge=0)
    findings: int = Field(default=0, ge=0)
    detail: str | None = None
    notes: list[str] = Field(default_factory=list)


@dataclass
class AdapterResult:
    status: ToolStatus
    findings: list[Finding] = field(default_factory=list)
    detail: str | None = None
    notes: list[str] = field(default_factory=list)
    duration_ms: int = 0


@dataclass
class ScanContext:
    scan_id: UUID
    tree: Path
    """Root of the audit snapshot. Tools only ever see this copy, never the user's repository."""
    workdir: Path
    manifest: SnapshotManifest
    revision: RepositoryRevision
    timeout: float
    fingerprinter: SecretFingerprinter
    redactor: Redactor
    advisory_cache: Path
    update_advisories: bool
    now: datetime
    history_clone: Path | None = None
    _files: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        self._files = {f.path for f in self.manifest.files}

    # -- paths --------------------------------------------------------------------------------

    def relpath(self, reported: str, base: Path | None = None) -> str | None:
        """Map a path reported by a tool to a snapshot-relative path, or None if it escapes."""
        if not reported or "\x00" in reported:
            return None
        anchor = base or self.tree
        candidate = Path(reported)
        if candidate.is_absolute():
            try:
                rel = candidate.relative_to(anchor)
            except ValueError:
                try:
                    rel = candidate.resolve().relative_to(anchor.resolve())
                except (ValueError, OSError):
                    return None
        else:
            rel = candidate
        text = rel.as_posix()
        try:
            return validate_relpath(text)
        except ValueError:
            return None

    def in_snapshot(self, path: str) -> bool:
        return path in self._files

    # -- evidence -----------------------------------------------------------------------------

    def read_lines(self, path: str, start: int, end: int) -> list[str] | None:
        if not self.in_snapshot(path) or start < 1 or end < start:
            return None
        end = min(end, start + MAX_EVIDENCE_LINES - 1)
        try:
            text = (self.tree / path).read_bytes().decode("utf-8", errors="replace")
        except OSError:
            return None
        lines = text.splitlines()
        if end > len(lines):
            return None
        return lines[start - 1 : end]

    def code_span(self, path: str, start: int, end: int) -> CodeSpanEvidence | None:
        lines = self.read_lines(path, start, end)
        if lines is None:
            return None
        quote = self.redactor.redact("\n".join(lines))[:MAX_QUOTE_CHARS]
        return CodeSpanEvidence(
            path=path,
            start_line=start,
            end_line=start + len(lines) - 1,
            quote=quote,
            sha256=normalized_sha256(lines),
        )


def normalized_sha256(lines: list[str]) -> str:
    """Hash of lines with trailing whitespace removed, so formatting noise does not matter."""
    return hashlib.sha256("\n".join(line.rstrip() for line in lines).encode("utf-8")).hexdigest()


def fingerprint(category: Category, *parts: str) -> str:
    digest = hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()[:24]
    return f"fp1:{category.value}:{digest}"


def result_hash(raw: Any) -> str:
    canonical = json.dumps(raw, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def make_finding(
    ctx: ScanContext,
    *,
    fingerprint_value: str,
    title: str,
    description: str,
    category: Category,
    kind: FindingKind,
    severity: Severity,
    confidence: Confidence,
    status: VerificationStatus,
    evidence: list[Evidence],
    source: Source,
    locations: list[Location] | None = None,
    cwe: list[str] | None = None,
    owasp: list[str] | None = None,
    cve: list[str] | None = None,
    remediation: Remediation | None = None,
    reachability: Reachability = Reachability.NOT_ASSESSED,
    preconditions: list[str] | None = None,
    impact: str | None = None,
    requires_dynamic_validation: bool = False,
) -> Finding:
    sighting = Sighting(scan_id=ctx.scan_id, at=ctx.now)
    return Finding(
        finding_id=uuid4(),
        fingerprint=fingerprint_value,
        scan_id=ctx.scan_id,
        repository_revision=ctx.revision,
        title=ctx.redactor.redact(title)[:500],
        description=ctx.redactor.redact(description)[:20_000],
        category=category,
        kind=kind,
        cwe=sorted(set(cwe or [])),
        owasp=sorted(set(owasp or [])),
        cve=sorted(set(cve or [])),
        severity=severity,
        confidence=confidence,
        verification_status=status,
        reachability=reachability,
        requires_dynamic_validation=requires_dynamic_validation,
        locations=locations or [],
        evidence=evidence,
        preconditions=preconditions or [],
        impact=impact,
        remediation=remediation,
        sources=[source],
        first_seen=sighting,
        last_seen=sighting,
    )


class Adapter(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def executables(self) -> tuple[str, ...]: ...
    @property
    def version_args(self) -> tuple[str, ...]: ...
    @property
    def env(self) -> Mapping[str, str]: ...

    def scan(self, ctx: ScanContext, executable: str, version: str) -> AdapterResult: ...


def parse_json(stdout: bytes) -> Any:
    return json.loads(stdout.decode("utf-8", errors="replace") or "null")
