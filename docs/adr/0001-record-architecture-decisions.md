# ADR-0001: Record architecture decisions

- **Status:** accepted
- **Date:** 2026-11-30

## Context

d3argus makes security-relevant design choices whose reasons are easy to lose: why roles have no tools, why the release gate is code, why some scanners are excluded. Reviewers and contributors need to see the reasoning, not only the result.

## Decision

Significant decisions are recorded as short Architecture Decision Records in `docs/adr/`, numbered sequentially, using the sections Context, Decision, Consequences and, where useful, Alternatives considered.

An ADR starts as **proposed**, becomes **accepted** once approved, and is never edited after that except to mark it **superseded** with a link to its replacement.

## Consequences

- Changes to security-sensitive behavior need an ADR or a reference to an existing one.
- The threat model links to ADRs instead of repeating their reasoning.
