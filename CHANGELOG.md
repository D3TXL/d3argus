# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project will use [Semantic Versioning](https://semver.org/spec/v2.0.0.html) from its first release.

## [Unreleased]

### Added

- `d3argus dashboard`: a local app on 127.0.0.1 to run audits with live progress, explore findings and their evidence, walk the attack surface, and chat about an audit.
- Chat grounded in an audit's report, with citations that open the finding. Models from Ollama (local), Anthropic (official SDK) or OpenAI.
- Model manager: list, download with progress and remove Ollama models; store Anthropic and OpenAI keys in the operating system's keychain.
- A single egress client: fixed host per provider, HTTPS only, no redirects, environment proxies ignored, SDK machine-description headers stripped, pattern-based secret masking, a transfer preview the server enforces, and a local ledger of every request (sizes and hashes, never content).
- Local server protections: per-launch token in the URL fragment, Host and Origin checks against DNS rebinding and CSRF, strict Content Security Policy, capped request bodies.
- End-to-end tests in a real browser, including stored XSS and keyboard-only navigation.
- Accepted risks: `policy.accepted` in user configuration marks reviewed findings by scanner rule and path, with a reason and an expiry. They stay in the report as `accepted_risk` and no longer drive the verdict. In-repository configuration cannot accept risks.
- Context engine: routes, guards and data access recovered by parsing Next.js (App Router, Pages API, server actions, middleware and proxy matchers), Express and FastAPI applications, with nothing imported or executed.
- `d3argus routes`, and a `context/v1` section in every audit report.
- Review checks for unauthenticated sensitive routes, webhooks without signature verification, and record lookups by id without an owner or tenant filter. They are always `needs_review` and never block on their own.
- Fixture applications with hand-labeled ground truth; route and guard extraction is held to at least 95% precision and recall.

### Fixed

- The chat context named the audited repository by its full path on Windows; it now uses only the folder name on every platform.
- Ollama silently dropped the start of long prompts (the audit) beyond its small default context; the context window is now sized to each request.
- The subprocess environment test compared JSON-escaped Windows paths as raw bytes.

### Earlier in this release

- Deterministic audits with `d3argus scan`: snapshot, inventory, scanners, evidence validation, release gate and a `report/v1` JSON report.
- Adapters for Gitleaks, OSV-Scanner, Opengrep/Semgrep CE and Trivy, run in an isolated subprocess runner.
- Secret scanning of git history from a sanitized clone that cannot execute repository-controlled git configuration.
- Sixteen first-party SAST rules for Python, JavaScript/TypeScript, Prisma and GitHub Actions, with tests.
- Release verdicts (BLOCKED, INSUFFICIENT COVERAGE, REVIEW REQUIRED, CONDITIONAL PASS) mapped to exit codes.
- Cross-audit tracking: new, recurring and resolved findings with stable fingerprints.
- `d3argus status`, `findings`, `report` and `purge`.
- Local SQLite storage (ADR-0009); snapshots deleted after each audit by default.

- `d3argus scan --dry-run`: an isolated, read-only manifest of what an audit would cover, with content hashes, every exclusion and its reason, coverage gaps, and the checked-out revision.
- `d3argus doctor`, `d3argus init` and `d3argus version`, with documented exit codes.
- Strict configuration loading: a safe YAML subset and schemas that reject unknown keys and type coercion.
- In-repository `.d3argus.yml` support, reported but only applied when the user opts in (ADR-0008).
- `finding/v1` schema with invariants and an exported JSON Schema.
- Provider interface with normalized errors, a scripted fake provider, and a contract test suite.
- Security test suite: symlink and hard-link escapes, swaps between inspection and open, FIFOs, hostile file names, terminal escape injection and hostile YAML.
- CI on Linux, macOS and Windows with Python 3.12 and 3.13, dependency audit, secret scanning and a build smoke test.

- Architecture overview with component and audit lifecycle diagrams.
- Threat model for the auditor itself.
- Draft finding model (`finding/v1`).
- Design for AI review roles, verification and adjudication, and privacy controls.
- Scope, limitations and support matrix.
- ADR-0001 to ADR-0007.
- Security policy, contribution guide, code of conduct, issue and pull request templates.
