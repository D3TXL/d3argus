# Architecture overview

> **Status: proposed.** This is the target design for v1. Nothing described here is implemented yet.
> Progress is tracked in the [roadmap](../../ROADMAP.md); individual decisions live in [ADRs](../adr/).

## Goals

- Static security review of a local repository the user is authorized to audit.
- Every finding carries evidence that can be checked mechanically against an exact repository revision.
- Useful with no LLM at all, better with one, more trustworthy with two independent ones.
- One engine behind the CLI, CI usage and the local dashboard.

## Non-goals for v1

- Active testing of any kind. No requests to running services, no payloads, no network or host scanning.
- Changing the audited repository. v1 is read-only; fixes are offered as diffs for a human to apply.
- Hosting anything. There is no d3argus server, account, telemetry or billing.

## System context

```mermaid
flowchart LR
    dev([Developer]) -->|CLI or browser on localhost| core[d3argus<br/>local process]
    core -->|read-only snapshot| repo[(Audited repository)]
    core -->|subprocess, allowlisted argv| tools[Scanners<br/>Gitleaks, OSV-Scanner,<br/>Trivy, SAST engine]
    core -->|HTTPS, redacted context,<br/>only if configured| llm[LLM providers<br/>Anthropic, OpenAI, local]
    core -->|explicit update only| db[(Advisory databases)]
    core --> state[(Local state<br/>SQLite + snapshots)]
```

Everything runs as the invoking user on their machine or CI runner. The only outbound connections are the ones the user configured: LLM providers, and advisory database or tool downloads that the user triggers explicitly.

## Components

```mermaid
flowchart TB
    subgraph interfaces[Interfaces]
        CLI[CLI]
        API[Local API]
        UI[Dashboard]
    end
    subgraph engine[Engine]
        ORC[Orchestrator<br/>state machine, budgets, checkpoints]
        POL[Policy<br/>scope, egress, execution, release gate]
    end
    subgraph analysis[Analysis]
        WS[Workspace<br/>snapshot, safe reads, hashes]
        CTX[Context engine<br/>inventory, parsers, component graph]
        SCN[Scanner adapters<br/>sandboxed runner]
        ROL[Review roles<br/>blue, red, purple, ciso]
    end
    subgraph boundary[Egress boundary]
        RED[Redactor]
        EGR[Egress guard]
        PRV[Provider adapters]
    end
    subgraph results[Results]
        VER[Verification<br/>evidence, dedup, adjudication]
        REM[Remediation]
        REP[Reporting]
        DB[(Storage)]
    end

    UI --> API --> ORC
    CLI --> ORC
    ORC --> POL
    ORC --> WS --> CTX
    ORC --> SCN
    ORC --> ROL --> RED --> EGR --> PRV
    SCN --> VER
    ROL --> VER
    VER --> REM
    VER --> REP
    ORC --> DB
```

| Component | Responsibility | Must never |
| --- | --- | --- |
| **Orchestrator** | Drives the audit state machine, schedules work, enforces budgets, timeouts and retry limits, persists checkpoints. | Execute anything proposed by a model. |
| **Policy** | Pure functions that answer: is this path in scope, may these bytes leave the machine, may this tool run with these arguments, what is the release verdict. | Take policy from the audited repository. |
| **Workspace** | Validates scope, builds an immutable snapshot of in-scope files with hashes, serves all reads, records exclusions. | Follow symlinks or submodules out of the root, or read outside it. |
| **Context engine** | Inventory, language and framework detection, parsing, and a component graph such as `route → middleware → handler → data access`. | Run project code or install dependencies. |
| **Scanner adapters** | Run pinned tools with fixed argument templates against the snapshot and normalize their output into the finding schema. | Treat a failed or timed-out scanner as "no findings". |
| **Review roles** | Versioned prompt and output schema per role. A role call maps bounded context to validated structured output. | Have tools, network access or file access of their own ([ADR-0003](../adr/0003-tool-less-review-roles.md)). |
| **Redactor** | Masks secrets and configured personal data in anything that leaves the machine or is stored at rest. | Be bypassable: it runs inside the egress guard, not before it. |
| **Egress guard** | The single HTTP client. Destination allowlist from user config, payload size limits, budget reservation, transfer ledger. | Fall back to a provider the user did not authorize. |
| **Provider adapters** | Anthropic and OpenAI first. Normalize structured output, errors, usage and cost. | Hide which model actually answered. |
| **Verification** | Deterministic evidence checks, independent review, deduplication, adjudication rules. | Accept a finding on model agreement alone. |
| **Remediation** | Fix guidance in two depths, suggested diffs, task export for coding agents, re-verification after fixes. | Apply changes to the repository. |
| **Reporting** | Markdown, HTML, JSON and SARIF rendered from stored data. | Emit untrusted content as executable markup. |
| **Storage** | SQLite through the standard library ([ADR-0009](../adr/0009-standard-library-sqlite.md)), user-only file permissions, versioned schema. | Store detected secrets in plaintext. |

The CLI and the local API are thin. Both call the same engine functions, so anything the dashboard can do is scriptable and testable without a browser.

## Audit lifecycle

The orchestrator is an explicit, persisted state machine. Every transition is written to storage before the next stage starts, which is what makes `cancel` and `resume` reliable.

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> SNAPSHOT: scope validated
    SNAPSHOT --> INVENTORY
    INVENTORY --> CONTEXT_BUILDING
    CONTEXT_BUILDING --> STATIC_ANALYSIS
    STATIC_ANALYSIS --> AI_REVIEW: providers configured
    STATIC_ANALYSIS --> VERIFICATION: deterministic only
    AI_REVIEW --> VERIFICATION
    VERIFICATION --> RISK_ASSESSMENT
    RISK_ASSESSMENT --> REPORTING
    REPORTING --> COMPLETED
    REPORTING --> PARTIAL: stages skipped or budget exhausted
    COMPLETED --> [*]
    PARTIAL --> [*]
```

`FAILED` and `CANCELLED` are reachable from every non-terminal state and are omitted from the diagram for readability.

| Stage | What happens | Deterministic |
| --- | --- | --- |
| `CREATED` | Scope is resolved and validated: canonical root, authorization confirmation, profile, budget, allowed destinations. | Yes |
| `SNAPSHOT` | In-scope files are copied into a content-addressed audit workspace with SHA-256 hashes, together with the commit id and working tree state. All later stages read from the snapshot, never from the live tree ([ADR-0005](../adr/0005-immutable-audit-snapshot.md)). | Yes |
| `INVENTORY` | Languages, frameworks, manifests, lockfiles, CI and deployment files. Exclusions are recorded with a reason. | Yes |
| `CONTEXT_BUILDING` | Parsing and the component graph: routes, middleware, handlers, data models, external calls, sensitive operations, trust boundaries. | Yes |
| `STATIC_ANALYSIS` | Scanners run against the snapshot; results are normalized; secrets are masked before storage. | Yes |
| `AI_REVIEW` | Blue roles and Red independent discovery run in parallel on the same context slices. Red does not see Blue's output. Red then challenges the combined candidate list. | No |
| `VERIFICATION` | Evidence validation, independent review, deduplication, adjudication. | Mostly |
| `RISK_ASSESSMENT` | Release gate evaluated in code. The CISO role writes the summary but cannot change the verdict. | Gate: yes |
| `REPORTING` | Reports are rendered from stored data. Coverage gaps and skipped work are listed explicitly. | Yes |

Each model task is keyed by a hash of `(role, prompt version, model id, context hash, schema version)`. That makes retries idempotent, lets `resume` skip finished work, and lets unchanged files reuse cached results in later audits.

`PARTIAL` is a real outcome, not an error. When a budget runs out or a scanner fails, the work already done is kept, the report is still produced, and the missing parts are named.

## Repository layout

Directories are added when the first real module lands in them, not before.

```text
d3argus/
├── src/d3argus/
│   ├── cli/            # commands; thin layer over the engine
│   ├── api/            # local HTTP API and SSE for the dashboard
│   ├── engine/         # orchestrator, state machine, budgets, checkpoints
│   ├── config/         # strict YAML subset, configuration schemas and loading
│   ├── policy/         # egress, execution and release-gate policies
│   ├── workspace/      # snapshot, safe file access, safe git, hashing
│   ├── context/        # inventory, framework detection, parsers, component graph
│   ├── scanners/       # sandboxed runner and one adapter per tool
│   ├── providers/      # LLM adapters, egress guard, usage and cost ledger
│   ├── roles/          # review roles: prompts and output schemas
│   ├── verification/   # evidence validation, dedup, adjudication, CVSS
│   ├── redaction/      # secret and personal data masking
│   ├── remediation/    # fix guidance, suggested diffs, agent task export
│   ├── reporting/      # Markdown, HTML, JSON, SARIF
│   ├── rules/          # SAST rules written for this project (MIT), shipped in the wheel
│   ├── storage/        # database models and migrations
│   ├── schemas/        # versioned public schemas: findings, config, events
│   └── testing/        # test doubles such as the scripted fake provider
├── web/                # dashboard; built assets ship inside the Python wheel
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── security/       # traversal, symlinks, injection, redaction, egress
│   └── fixtures/       # small sample apps; parsed, never executed
├── benchmarks/         # labeled corpus and scoring harness
├── schemas/            # exported JSON Schemas, checked for drift in CI
└── docs/
```

A few choices here are deliberate:

- **`roles/`, not `agents/`.** In v1 these are bounded review functions without tools. The package name should not suggest capabilities they do not have.
- **No `security/` catch-all.** Workspace isolation, redaction and policy change for different reasons and get reviewed by different tests, so they are separate packages. Changes under `policy/`, `workspace/`, `redaction/` and `providers/` require security review (see [CONTRIBUTING](../../CONTRIBUTING.md)).
- **`rules/` is first-party** and lives inside the package so installed copies always have them. Shipping our own SAST rules avoids redistributing third-party rule sets with restrictive licenses ([ADR-0007](../adr/0007-sast-engine-and-rule-licensing.md)).
- **The dashboard is built at release time** and served from the wheel, so users never need Node.js.

## Technology choices

| Area | Choice | Reasoning |
| --- | --- | --- |
| Language | Python 3.12+ | Mature parsing and security tooling, first-class LLM API support, and the stdlib `ast` module for Python targets. Typed with mypy in strict mode. |
| CLI | Typer, Rich | Predictable argument parsing, readable output. Untrusted strings are printed with markup disabled and control characters escaped. |
| Local API | FastAPI, Uvicorn | Async, Pydantic-native, Server-Sent Events through streaming responses. |
| Schemas | Pydantic v2 | One source of truth for findings, config and events; JSON Schema export for external consumers. |
| Storage | SQLite via the standard library | Zero operations, one file per user, WAL mode, no ORM to audit ([ADR-0009](../adr/0009-standard-library-sqlite.md)). PostgreSQL is never required. |
| HTTP | httpx | One client for every outbound request, so the egress guard is a single choke point ([ADR-0006](../adr/0006-thin-provider-adapters.md)). |
| Parsing | stdlib `ast`, tree-sitter | AST-based extraction of routes, middleware and calls for Python and JS/TS. Regex only for things that are genuinely lexical, like secret patterns. |
| Config | YAML via a safe loader into Pydantic models with unknown keys rejected | No tags, no code, no commands in configuration. |
| Credentials | `keyring` | macOS Keychain, Windows Credential Manager, Secret Service on Linux. Environment variables are supported for CI, with a warning. |
| Packaging | uv, hatchling, PyPI | `uv tool install d3argus` or `pipx install d3argus`. |
| Frontend | TypeScript, React, Vite, Tailwind CSS, Radix-based components, TanStack Query, Recharts, React Flow | Accessible primitives, typed data fetching, graph rendering for architecture and attack-path views. |
| Testing | pytest, Hypothesis, Vitest, Playwright | Property-based tests for path policy and redaction, end-to-end tests against real audits. |
| Quality | Ruff, mypy, pre-commit | Enforced in CI. |

Not used, on purpose: LangChain, LangGraph, CrewAI, AutoGen and similar frameworks. The orchestration this project needs is a small state machine that the threat model depends on being easy to read. Redis, PostgreSQL, Kafka, Kubernetes and vector databases are also out until there is a measured need.

### Scanner candidates

Third-party tools are not redistributed. Users install them, or run an explicit install command that downloads pinned versions and verifies checksums and published signatures. Licenses below are re-verified at integration time, together with binary provenance.

| Tool | Purpose | Engine license | Rules / data | Notes |
| --- | --- | --- | --- | --- |
| Gitleaks | Secrets in files and git history | MIT | Bundled rules, MIT | History scans shell out to `git log -p`; runs against a sanitized clone ([T-05](../threat-model/auditor.md#threats)). |
| OSV-Scanner | Known-vulnerable dependencies from lockfiles | Apache-2.0 | OSV data, license varies per source | Offline mode with a local database. |
| Trivy | Dockerfile, Compose, IaC and CI misconfiguration | Apache-2.0 | Check bundle and databases, to verify | Used for configuration scanning; overlap with OSV-Scanner to be measured. |
| Opengrep or Semgrep CE | SAST | LGPL-2.1 | Semgrep Registry rules are under the Semgrep Rules License v1.0, which is not an open source license | d3argus ships its own rules and never bundles Registry rules. |

## Further reading

- [AI review: roles and providers](ai-review.md)
- [Verification and adjudication](verification.md)
- [Finding model](finding-model.md)
- [Privacy and data handling](privacy.md)
- [Threat model](../threat-model/auditor.md)
- [Scope and limitations](../scope-and-limitations.md)
