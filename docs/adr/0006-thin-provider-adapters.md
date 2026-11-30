# ADR-0006: Thin HTTP provider adapters and a single egress point

- **Status:** accepted
- **Date:** 2026-11-30

## Context

d3argus needs to call several LLM providers, enforce a destination allowlist, redact every outgoing payload, account for cost and keep a ledger. Vendor SDKs each bring their own HTTP client, retry logic and dependency tree. Agent frameworks add abstractions that hide exactly the control flow the threat model needs to see.

## Decision

- Provider adapters are small modules on top of one shared `httpx` client owned by the egress guard. No other module may open network connections, which is checked in CI.
- Each adapter maps the provider's API for structured output, errors and usage onto a common interface, with contract tests against recorded responses.
- No LangChain, LangGraph, CrewAI, AutoGen or similar framework.

## Consequences

- Redaction, allowlisting, budgets and the ledger cannot be bypassed by a library opening its own connection.
- Adapters must be kept current with provider API changes. Contract tests catch regressions; the surface is small.
- Fewer transitive dependencies to audit.

## Amendment (Phase 4)

The Anthropic adapter uses Anthropic's official Python SDK, which accepts an injected HTTP client.
d3argus constructs that client in the egress module, so the SDK's traffic passes the same
destination check, and the base URL is passed explicitly so `ANTHROPIC_BASE_URL` cannot redirect it.
The OpenAI and Ollama adapters stay thin HTTP adapters. The single-egress rule is now enforced by a
test that fails when any module outside `providers/` imports an HTTP client.

## Alternatives considered

- **Official SDKs:** reasonable, and may be reconsidered per provider if an API becomes hard to follow. They would need to be wired through the shared client and transport hooks to keep the single egress point.
