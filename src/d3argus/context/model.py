"""The ``context/v1`` model: what the application exposes and how it is protected.

Everything here is derived from parsing the snapshot. Edges that come from approximations (for
example, applying a middleware ``matcher`` pattern) are marked ``inferred``.
"""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

MAX_TEXT = 300


def _clip(value: Any) -> Any:
    """Names and paths come from the audited code; keep them bounded."""
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[: MAX_TEXT - 1] + "…"
    return value


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SourceRef(_Model):
    path: str
    line: int = Field(ge=1)
    symbol: str | None = None

    _clip_symbol = field_validator("symbol", mode="before")(_clip)


class Guard(_Model):
    kind: Literal["middleware", "dependency", "decorator", "call", "wrapper"]
    name: str
    ref: SourceRef
    inferred: bool = False

    _clip_name = field_validator("name", mode="before")(_clip)
    """True when the guard applies through an approximation, such as a matcher pattern."""


class DataAccess(_Model):
    kind: Literal["prisma", "raw_sql", "orm"]
    operation: str
    model: str | None = None
    ref: SourceRef
    filters: list[str] = Field(default_factory=list)
    """Field names used to select records (for example ``id``, ``orgId``)."""

    _clip_fields = field_validator("operation", "model", mode="before")(_clip)


Framework = Literal["nextjs-app", "nextjs-pages", "nextjs-action", "express", "fastapi"]


class Route(_Model):
    framework: Framework
    method: str
    path: str
    handler: SourceRef
    guards: list[Guard] = Field(default_factory=list)
    data_access: list[DataAccess] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)
    signature_check: SourceRef | None = None
    """Where the handler verifies a webhook signature, when it does."""
    ownership_check: SourceRef | None = None
    """First place the handler reads an owner or tenant field (for example ``project.ownerId``)."""

    _clip_path = field_validator("path", mode="before")(_clip)

    @property
    def mutating(self) -> bool:
        return self.method in {"POST", "PUT", "PATCH", "DELETE", "ANY"}

    @property
    def guarded(self) -> bool:
        return bool(self.guards)


class DetectedFramework(_Model):
    name: str
    evidence: str


class ApplicationContext(_Model):
    schema_version: Literal["context/v1"] = "context/v1"
    frameworks: list[DetectedFramework] = Field(default_factory=list)
    routes: list[Route] = Field(default_factory=list)
    files_parsed: int = 0
    parse_errors: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
