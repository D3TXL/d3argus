"""The ``report/v1`` document: everything an audit did, found and could not do."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from d3argus.context.model import ApplicationContext
from d3argus.policy.release_gate import GateResult
from d3argus.scanners.base import ToolRun
from d3argus.schemas.finding import Finding, RepositoryRevision


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ManifestSummary(_Model):
    files: int
    bytes: int
    exclusions: int
    coverage_gaps: int
    truncated: bool
    content_sha256: str


class Inventory(_Model):
    languages: dict[str, int] = Field(default_factory=dict)
    manifests: list[str] = Field(default_factory=list)


class Changes(_Model):
    previous_scan: UUID | None = None
    new: int = 0
    recurring: int = 0
    resolved: int = 0


class AuditReport(_Model):
    schema_version: Literal["report/v1"] = "report/v1"
    tool_version: str
    scan_id: UUID
    started_at: datetime
    finished_at: datetime
    root: str
    profile: Literal["deterministic"] = "deterministic"
    state: str
    revision: RepositoryRevision
    manifest: ManifestSummary
    inventory: Inventory
    tools: list[ToolRun]
    history_note: str
    coverage_gaps: list[str]
    gate: GateResult
    changes: Changes
    context: ApplicationContext | None = None
    """Routes, guards and data access recovered from the code; None if the engine failed."""
    findings: list[Finding]
    limitations: list[str]

    @property
    def active_findings(self) -> list[Finding]:
        return [f for f in self.findings if f.verification_status.value != "rejected"]
