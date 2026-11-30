"""Scanner test doubles that produce real findings through the same helpers as real adapters."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType

from d3argus.scanners.base import (
    AdapterResult,
    ScanContext,
    ToolStatus,
    fingerprint,
    make_finding,
)
from d3argus.schemas.finding import (
    Category,
    Confidence,
    FindingKind,
    Location,
    ScannerSource,
    Severity,
    VerificationStatus,
)


@dataclass
class Hit:
    path: str
    line: int
    severity: Severity = Severity.HIGH
    status: VerificationStatus = VerificationStatus.CONFIRMED
    rule: str = "fake-rule"


@dataclass
class FakeAdapter:
    name: str
    hits: list[Hit] = field(default_factory=list)
    status: ToolStatus = ToolStatus.OK
    executables: tuple[str, ...] = ("fake",)
    version_args: tuple[str, ...] = ("--version",)
    env: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))

    def scan(self, ctx: ScanContext, executable: str, version: str) -> AdapterResult:
        if self.status is not ToolStatus.OK:
            return AdapterResult(self.status, detail="simulated failure")
        findings = []
        for hit in self.hits:
            span = ctx.code_span(hit.path, hit.line, hit.line)
            assert span is not None, f"{hit.path}:{hit.line} not in snapshot"
            findings.append(
                make_finding(
                    ctx,
                    fingerprint_value=fingerprint(
                        Category.INJECTION, self.name, hit.rule, hit.path, span.sha256
                    ),
                    title=f"{hit.rule} in {hit.path}",
                    description="Synthetic finding for tests.",
                    category=Category.INJECTION,
                    kind=FindingKind.VULNERABILITY,
                    severity=hit.severity,
                    confidence=Confidence.HIGH,
                    status=hit.status,
                    evidence=[span],
                    source=ScannerSource(tool=self.name, version="1.0", rule=hit.rule),
                    locations=[Location(path=hit.path, start_line=hit.line, end_line=hit.line)],
                ),
            )
        return AdapterResult(ToolStatus.OK, findings)


def always_found(adapter: object) -> tuple[str, str]:
    return "/usr/bin/fake", "1.0"
