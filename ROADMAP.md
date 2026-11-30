# Roadmap

d3argus is built in phases. A phase closes only when its exit criteria are met, with test results to show for it. This file is also the project's status record.

## Status

| Phase | Name | Status |
| :---: | --- | --- |
| 0 | Architecture and threat model | Done |
| 1 | Secure foundation | Done |
| 2 | Deterministic scanning | Done |
| 3 | Context engine | Done |
| 4 | Security Command Center: dashboard, chat and models | **In progress** |
| 5 | AI review: Blue | Planned |
| 6 | AI review: Red and Purple | Planned |
| 7 | Risk assessment and remediation | Planned |
| 8 | Extended coverage | Planned |
| 9 | Hardening and benchmark | Planned |
| 10 | Public release | Planned |

**Current focus:** finishing Phase 4, the Security Command Center. The desktop app, live operations, Command Center, chat and model manager work and are tested against real local models; what remains is a check against a cloud provider. Feedback on the [architecture](docs/architecture/overview.md), [threat model](docs/threat-model/auditor.md) and [ADRs](docs/adr/) is always welcome through a [design feedback issue](https://github.com/D3TXL/d3argus/issues/new?template=design_feedback.yml).

---

## Phase 0: Architecture and threat model

Design only, no implementation code.

- [x] Architecture overview, component and lifecycle diagrams
- [x] Threat model for the auditor itself
- [x] Finding model draft
- [x] Privacy and verification design
- [x] Scope, limitations and support matrix
- [x] Initial ADRs
- [x] Design review and approval of proposed ADRs (ADR-0007 is settled in Phase 2)

**Exit:** proposed ADRs accepted or revised; open decisions resolved. *Met on 2026-11-30.*

## Phase 1: Secure foundation

- [x] Package scaffold: uv, hatchling, Ruff, mypy in strict mode, pytest with branch coverage
- [x] Strict configuration: a safe YAML subset (no tags, anchors, aliases, merge or duplicate keys), schemas that reject unknown keys and type coercion
- [x] In-repository configuration treated as untrusted and not applied by default ([ADR-0008](docs/adr/0008-repository-configuration-is-untrusted.md))
- [x] `finding/v1` schema with invariants, exported as [JSON Schema](schemas/finding-v1.schema.json) and checked for drift
- [x] Workspace isolation: root validation, descriptor-relative reads with `O_NOFOLLOW`, identity checks against swaps, no symlink or submodule traversal, hard-link, FIFO and device handling, limits, manifests and lockfiles protected from exclusion
- [x] Revision detection by reading `.git` directly, never by running git
- [x] CLI: `version`, `doctor`, `init`, `scan --dry-run`, with [documented exit codes](docs/cli.md#exit-codes) and terminal-safe output
- [x] Provider interface, normalized errors, scripted fake provider and a contract suite for future adapters
- [x] CI on Linux, macOS and Windows with Python 3.12 and 3.13, dependency audit, secret scan and build smoke test; actions pinned by commit SHA

Changed during the phase: SQLite storage moved to Phase 2, where the first persisted data appears, instead of shipping unused code now.

**Exit criteria**

- [x] `scan --dry-run` on fixture repositories produces a manifest listing files, hashes and every exclusion with its reason.
- [x] Security tests pass for path traversal, symlink escapes (file, directory, relative, loops), swaps between inspection and open, hard links, FIFOs, sockets, unreadable files, hostile file names and oversized files.
- [x] Configuration tests: unknown keys rejected, YAML tags and aliases rejected, in-repository configuration cannot relax policy.
- [x] Documented exit codes are implemented and tested.
- [x] CI is green on all three platforms with no provider API keys.

## Phase 2: Deterministic scanning

- [x] Audit engine with a persisted lifecycle state machine and SQLite storage ([ADR-0009](docs/adr/0009-standard-library-sqlite.md))
- [x] Snapshot copy written from the same read that hashes each file; deleted after the audit by default
- [x] Isolated tool runner: argument vectors, minimal environment, private `HOME`, timeouts, output caps, POSIX resource limits
- [x] Adapters for Gitleaks, OSV-Scanner, Opengrep/Semgrep CE and Trivy, with every reported path re-validated
- [x] Git history scanned from a sanitized clone; git versions with known local-clone vulnerabilities refused
- [x] Sixteen first-party SAST rules with positive and negative tests ([catalog](docs/scanners.md#rule-catalog))
- [x] Secrets masked in all stored text and tracked with a keyed HMAC
- [x] Evidence validation, deduplication, cross-audit tracking and the deterministic release gate
- [x] `scan`, `status`, `findings`, `report`, `purge`; JSON report (`report/v1`) with exported schema
- [x] CI job with real scanners (pinned, checksum-verified), rule tests, and d3argus auditing itself

**Exit criteria**

- [x] A full audit of the fixture applications works with no model configured.
- [x] Every scanner failure or timeout appears in coverage and is never reported as clean.
- [x] Synthetic secrets in fixtures are detected and never stored unmasked (every file in the data directory is checked).
- [x] A booby-trapped `.git/config` fixture executes nothing ([T-05](docs/threat-model/auditor.md#threats)).
- [x] Two consecutive runs on the same snapshot produce identical fingerprints.

## Phase 3: Context engine

- [x] Framework detection from manifests and imports: Next.js, Express and FastAPI, including monorepos
- [x] Parsing only, never importing or executing: tree-sitter for JavaScript and TypeScript, the standard library `ast` for Python
- [x] Next.js App Router handlers, Pages API routes, server actions, and `middleware`/`proxy` matchers
- [x] Express apps and routers across files, mount prefixes, middleware order and prefix-scoped middleware
- [x] FastAPI apps and routers, `include_router`, `Depends`/`Security`, `Annotated` aliases across modules
- [x] Data access with filter fields for Prisma, SQLAlchemy and raw SQL; webhook signature checks
- [x] Sensitive-operation tags; test code kept out of the attack surface
- [x] Three review checks: unauthenticated sensitive routes, unverified webhooks, record lookups without an owner filter ([details](docs/architecture/context.md#review-checks))
- [x] `d3argus routes`, and a `context/v1` section in every report

**Exit criteria**

- [x] Route and guard extraction reaches at least 95% precision and recall against hand-labeled ground truth for each reference application. Measured: 100% on the three fixture applications (29 routes); accuracy on real codebases is part of the Phase 9 benchmark.
- [x] Graph edges carry their source location and are reproducible.

Changed during the phase: incremental scope from `git diff` moved to Phase 8, together with the rest of incremental analysis. Building the context takes well under a second on the fixtures, so it is not a bottleneck yet, and the dashboard is a better use of the time.

## Phase 4: Security Command Center

A desktop app, started with `d3argus app` (or in a browser with `d3argus dashboard`), built on the same engine as the CLI ([guide](docs/dashboard.md)).

- [x] Run audits from the interface with live progress (Server-Sent Events); audit history
- [x] Findings explorer: filter by severity, status and text; evidence with the exact code that was audited; fixes at two levels
- [x] Attack-surface view built from the context engine: every route, its guards, its data access, its review items
- [x] Chat about an audit: answers grounded in that audit's report, citing findings as [F1], [F2]…; the model has no tools ([ADR-0003](docs/adr/0003-tool-less-review-roles.md))
- [x] Model manager: local models through [Ollama](https://ollama.com) (list, download with progress, remove); Anthropic and OpenAI keys in the operating system's keychain
- [x] The shared egress client: masking at the last step before the network, a preview the server enforces, a local transfer ledger, a fixed host per provider ([ADR-0006, amended](docs/adr/0006-thin-provider-adapters.md))
- [x] Local server on `127.0.0.1` only, with a per-launch token, Host and Origin checks, a strict Content Security Policy and no third-party assets
- [x] Desktop app in a native window, and a `d3argus.app` bundle for macOS
- [x] Live operations: every audit step reported as it runs, from structured engine events
- [x] Command Center: the whole audit on one screen
- [x] Local models through [LM Studio](https://lmstudio.ai): list from disk, start the server on loopback, load with a context sized to the audit, unload
- [x] Model catalog for security work and a Toolbox of security tools

**Exit criteria**

- [x] End-to-end tests drive the built interface in a real browser against a real server and the real audit engine. The scanner and the chat model in that job are scripted, so it needs no external tools or keys.
- [x] CSRF, DNS rebinding and stored XSS tests pass; untrusted text from audited code and from models is never rendered as HTML.
- [x] No unredacted synthetic secret appears in captured egress: secrets in code evidence and in typed messages are masked before any provider sees them.
- [x] Everything works with no model configured; the core flows are tested with the keyboard alone.
- [x] Chat verified by hand against a real local model: llama3.2:3b through Ollama 0.40.19 answered a question about the sample audit in about 6 seconds, citing the right finding. Downloading the model from the Models page was verified the same way.
- [x] Chat verified by hand against a larger local model: Qwen3 30B A3B (MLX, 4-bit) in LM Studio answered "what should I fix first" about the sample audit in 21.5 seconds from the app, citing F1, F4 and F15, with 4,622 tokens in.
- [ ] Chat verified by hand against a cloud provider (the Anthropic and OpenAI adapters are contract-tested against recorded responses).

## Phase 5: AI review: Blue

Anthropic, OpenAI and local adapters on the shared egress client. Budgets with reservations, local response cache. First roles: BLUE-01, BLUE-02, BLUE-06 and RED-04 ([why these](docs/architecture/ai-review.md#rollout-order)).

**Exit criteria**

- Contract tests run against recorded responses; CI needs no API keys.
- Budgets are never exceeded in tests, including on retries and cancellations.
- Every model finding either passes evidence validation or is rejected with a recorded reason.

## Phase 6: AI review: Red and Purple

Independent Red discovery and challenge, cross-provider independent review, deduplication, adjudication rules, CVSS 4.0 calculation.

**Exit criteria**

- Adjudication rules are covered by table-driven tests.
- First benchmark run across the four configurations, with numbers published as measured.

## Phase 7: Risk assessment and remediation

CISO summary, remediation guidance at two levels, suggested diffs (never applied), task export for coding agents in Markdown and JSON, `verify` for re-analysis, Markdown and HTML reports.

**Exit criteria**

- Full loop on a fixture: detect, export a task, fix by hand, re-verify. A finding becomes `fixed` only after re-analysis.
- The HTML report passes the XSS test suite.

## Phase 8: Extended coverage

Remaining roles, Gemini and OpenAI-compatible endpoints, SARIF, CycloneDX SBOM, CI integration, incremental analysis from `git diff`, configurable policies, more frameworks and patterns for the context engine (app factories, Express `router.route()` chains, Flask, NestJS). Prioritized by benchmark results.

**Exit:** SARIF validates against the schema and uploads to GitHub code scanning; each new role shows a measured benefit or is left out.

## Phase 9: Hardening and benchmark

Self-audit with d3argus, threat model update, isolation tests, dependency and license review, cross-platform and performance testing, published benchmark.

**Exit:** no known blocking issues; `THIRD_PARTY_NOTICES` complete; the benchmark is reproducible from a single script.

## Phase 10: Public release

Packaging on PyPI with signed releases and build provenance, quick start, reproducible demo, screenshots, release notes.

**Exit:** clean install from PyPI on Linux, macOS and Windows; the demo reproduces from the documentation alone.

---

## Later, out of scope for v1

Dynamic validation in isolated environments, authorized staging targets, read-only cloud integrations, IDE integrations, a GitHub App, GitLab, a minimally scoped MCP server, pull request reviews, fixes applied with approval, organization policies, continuous advisory monitoring, a plugin SDK, a packaged desktop app.

Each of these will need its own threat model and acceptance criteria before work starts.
