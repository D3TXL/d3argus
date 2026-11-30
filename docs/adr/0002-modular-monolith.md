# ADR-0002: Modular monolith with one engine for every interface

- **Status:** accepted
- **Date:** 2026-11-30

## Context

d3argus has a CLI, CI usage and a local dashboard. It runs on one machine for one user. The workload is bursty and local: parse a repository, run a few scanners, make a bounded number of model calls.

## Decision

Build a single Python package with clear internal modules (workspace, context, scanners, roles, verification, reporting, and so on). The CLI and the local API are thin layers over the same engine functions. No services, queues or message brokers.

Module boundaries are enforced with import rules checked in CI, so that, for example, `roles/` cannot import `providers/` internals and only the egress guard can open network connections.

## Consequences

- One process to reason about in the threat model.
- Everything the dashboard can do is scriptable and testable without a browser.
- If a component ever needs to be split out, the module boundary is already there.

## Alternatives considered

- **Microservices or separate worker processes:** operational and security cost with no benefit for a single-user local tool.
- **Dashboard-first with logic in the API layer:** would make CI usage a second-class path.
