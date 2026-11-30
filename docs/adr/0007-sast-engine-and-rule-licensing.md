# ADR-0007: SAST engine and rule licensing

- **Status:** accepted
- **Date:** 2026-11-30

## Context

A pattern-based SAST engine is needed for JavaScript, TypeScript and Python. Semgrep Community Edition and its fork Opengrep are both licensed under LGPL-2.1. The rules in the Semgrep Registry, however, are distributed under the Semgrep Rules License v1.0, which is not an open source license and restricts use in competing products and SaaS offerings.

d3argus is MIT-licensed and must not redistribute content under incompatible terms, or steer users into terms they did not agree to.

## Decision

- d3argus invokes the engine as an external binary installed by the user. It does not vendor or link it.
- d3argus ships **its own rules** in `rules/`, under MIT, written for the supported frameworks and tested against labeled fixtures.
- d3argus does not bundle or automatically download Semgrep Registry rules. Users who have their own rights to other rule sets can point d3argus at them explicitly; reports then list the rule source.
- Both Opengrep and Semgrep CE are supported, because they share a rule format and JSON output. d3argus prefers `opengrep` when both are installed. Semgrep is always invoked with metrics and version checks disabled, so audits make no network requests. CI tests the rules with Semgrep CE 1.168.0.

## Consequences

- Rule coverage starts smaller and grows with the benchmark. Writing rules becomes a core contribution path.
- No license ambiguity in what the project distributes.
