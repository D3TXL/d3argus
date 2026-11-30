# Roadmap

d3argus is built in phases. A phase closes only when its exit criteria are met, with test results to show for it. This file is also the project's status record.

## Status

| Phase | Name | Status |
| :---: | --- | --- |
| 0 | Architecture and threat model | **In review** |
| 1 | Secure foundation | Next |
| 2 | Deterministic scanning | Planned |
| 3 | Context engine | Planned |
| 4 | AI review: Blue | Planned |
| 5 | AI review: Red and Purple | Planned |
| 6 | Risk assessment and remediation | Planned |
| 7 | Security Command Center (dashboard) | Planned |
| 8 | Extended coverage | Planned |
| 9 | Hardening and benchmark | Planned |
| 10 | Public release | Planned |

**Current focus:** review of the [architecture](docs/architecture/overview.md), [threat model](docs/threat-model/auditor.md) and [ADRs](docs/adr/). Feedback is welcome through a [design feedback issue](https://github.com/D3TXL/d3argus/issues/new?template=design_feedback.yml).

---

## Phase 0: Architecture and threat model

Design only, no implementation code.

- [x] Architecture overview, component and lifecycle diagrams
- [x] Threat model for the auditor itself
- [x] Finding model draft
- [x] Privacy and verification design
- [x] Scope, limitations and support matrix
- [x] Initial ADRs
- [ ] Design review and approval of proposed ADRs

**Exit:** proposed ADRs accepted or revised; open decisions resolved.

## Phase 1: Secure foundation

Package scaffold with uv, Ruff, mypy (strict) and pytest. Configuration loader with strict schemas. Finding schema `v1` with JSON Schema export. SQLite storage and migrations. Workspace: scope validation, path canonicalization, symlink and hard-link policy, snapshot with hashes. CLI: `version`, `doctor`, `init`, `scan --dry-run`. Provider interface and a deterministic fake provider. CI on Linux, macOS and Windows.

**Exit criteria**

- `scan --dry-run` on fixture repositories produces a snapshot manifest listing files, hashes and every exclusion with its reason.
- Security tests pass for path traversal, symlink escapes (file, directory, nested, relative), hard links, hostile file names and oversized files.
- Configuration tests: unknown keys rejected, YAML tags rejected, in-repo configuration cannot relax policy.
- Documented exit codes are implemented and tested.
- CI is green on all three platforms with no provider API keys.

## Phase 2: Deterministic scanning

Sandboxed tool runner (argument vectors only, minimal environment, timeouts, output caps). Adapters for Gitleaks, OSV-Scanner, the SAST engine chosen in [ADR-0007](docs/adr/0007-sast-engine-and-rule-licensing.md), and Trivy configuration scanning. History scanning on a sanitized clone. Normalization into findings, secret masking at rest, JSON report.

**Exit criteria**

- A full audit of the fixture applications works with no model configured.
- Every scanner failure or timeout appears in coverage and is never reported as clean.
- Synthetic secrets in fixtures are detected and never stored unmasked.
- A booby-trapped `.git/config` fixture executes nothing ([T-05](docs/threat-model/auditor.md#threats)).
- Two consecutive runs on the same snapshot produce identical fingerprints.

## Phase 3: Context engine

Inventory, framework detection (Next.js, Express-style Node, FastAPI), parsers, and the component graph from route to middleware to handler to data access. Sensitive-operation tagging. Incremental scope from `git diff`.

**Exit criteria**

- Route and guard extraction reaches at least 95% precision and recall against hand-labeled ground truth for each reference application.
- Graph edges carry their source location and are reproducible.
- Incremental mode lists which areas fall outside its scope and recommends a full audit when authentication, authorization or infrastructure files change.

## Phase 4: AI review: Blue

Anthropic and OpenAI adapters on the shared egress client. Redaction at egress, transfer preview, transfer ledger, budgets with reservations, local response cache. First roles: BLUE-01, BLUE-02, BLUE-06 and RED-04 ([why these](docs/architecture/ai-review.md#rollout-order)).

**Exit criteria**

- Contract tests run against recorded responses; CI needs no API keys.
- No unredacted synthetic secret appears in captured egress across the fixture corpus.
- Budgets are never exceeded in tests, including on retries and cancellations.
- Every model finding either passes evidence validation or is rejected with a recorded reason.

## Phase 5: AI review: Red and Purple

Independent Red discovery and challenge, cross-provider independent review, deduplication, adjudication rules, CVSS 4.0 calculation.

**Exit criteria**

- Adjudication rules are covered by table-driven tests.
- First benchmark run across the four configurations, with numbers published as measured.

## Phase 6: Risk assessment and remediation

Release gate, CISO summary, remediation guidance at two levels, suggested diffs (never applied), task export for coding agents in Markdown and JSON, cross-audit tracking, `verify` for re-analysis, Markdown and HTML reports.

**Exit criteria**

- Full loop on a fixture: detect, export a task, fix by hand, re-verify. A finding becomes `fixed` only after re-analysis.
- Release gate decisions are fully covered by tests.
- The HTML report passes the XSS test suite.

## Phase 7: Security Command Center

Local API with per-launch token, Host and Origin checks and a strict CSP. Server-Sent Events for live progress. Overview, Security Operations, Vulnerability Explorer, provider settings, audit history, architecture graph, cost view. Built against the real engine from the start; no mocked results.

**Exit criteria**

- Playwright end-to-end tests run against real audits, including deterministic-only ones.
- CSRF, DNS rebinding and stored XSS tests pass.
- Every page is usable with the keyboard alone.

## Phase 8: Extended coverage

Remaining roles, Gemini, Ollama and OpenAI-compatible endpoints, SARIF, CycloneDX SBOM, CI integration, advanced incremental analysis, configurable policies. Prioritized by benchmark results.

**Exit:** SARIF validates against the schema and uploads to GitHub code scanning; each new role shows a measured benefit or is left out.

## Phase 9: Hardening and benchmark

Self-audit with d3argus, threat model update, isolation tests, dependency and license review, cross-platform and performance testing, published benchmark.

**Exit:** no known blocking issues; `THIRD_PARTY_NOTICES` complete; the benchmark is reproducible from a single script.

## Phase 10: Public release

Packaging on PyPI with signed releases and build provenance, quick start, reproducible demo, screenshots, release notes.

**Exit:** clean install from PyPI on Linux, macOS and Windows; the demo reproduces from the documentation alone.

---

## Later, out of scope for v1

Dynamic validation in isolated environments, authorized staging targets, read-only cloud integrations, IDE integrations, a GitHub App, GitLab, a minimally scoped MCP server, pull request reviews, fixes applied with approval, organization policies, continuous advisory monitoring, a plugin SDK, a desktop app.

Each of these will need its own threat model and acceptance criteria before work starts.
