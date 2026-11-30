# ADR-0004: Evidence-gated adjudication and a release gate in code

- **Status:** accepted
- **Date:** 2026-11-30

## Context

Models produce plausible findings that are sometimes wrong: invented line numbers, misread control flow, missed guards. Multiple models often agree on the same mistake. A tool that reports those as fact loses its users' trust quickly, and one that lets a model decide whether a release is safe is unsafe by design.

## Decision

- Every finding must cite evidence that is validated in code against the audit snapshot before anything else happens.
- Final status (confirmed, probable, needs review, rejected, not applicable) is assigned by deterministic rules, not by a model and not by voting.
- A model-originated finding can only be **confirmed** if its evidence validates *and* an independent reviewer upheld it *and* its preconditions are visible in code.
- Refutations must carry validated counter-evidence.
- The release verdict (BLOCKED, INSUFFICIENT COVERAGE, REVIEW REQUIRED, CONDITIONAL PASS) is computed in code from adjudicated findings and coverage. The CISO role explains it and cannot override it.
- Rejected findings are kept with their reasons.

## Consequences

- Fewer findings reach *confirmed*, especially for business logic. This is intended.
- The rules are table-driven and exhaustively tested.
- The verdict is reproducible for a given set of findings and coverage.
