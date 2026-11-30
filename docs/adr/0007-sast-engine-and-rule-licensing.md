# ADR-0007: SAST engine and rule licensing

- **Status:** proposed, pending license review in Phase 2
- **Date:** 2026-11-30

## Context

A pattern-based SAST engine is needed for JavaScript, TypeScript and Python. Semgrep Community Edition and its fork Opengrep are both licensed under LGPL-2.1. The rules in the Semgrep Registry, however, are distributed under the Semgrep Rules License v1.0, which is not an open source license and restricts use in competing products and SaaS offerings.

d3argus is MIT-licensed and must not redistribute content under incompatible terms, or steer users into terms they did not agree to.

## Decision

- d3argus invokes the engine as an external binary installed by the user. It does not vendor or link it.
- d3argus ships **its own rules** in `rules/`, under MIT, written for the supported frameworks and tested against labeled fixtures.
- d3argus does not bundle or automatically download Semgrep Registry rules. Users who have their own rights to other rule sets can point d3argus at them explicitly; reports then list the rule source.
- Opengrep versus Semgrep CE is decided in Phase 2, based on output format stability, offline behavior, platform support and the license text at that time.

## Consequences

- Rule coverage starts smaller and grows with the benchmark. Writing rules becomes a core contribution path.
- No license ambiguity in what the project distributes.
