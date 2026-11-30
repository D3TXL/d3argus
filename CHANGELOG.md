# Changelog

All notable changes to this project are documented here. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project will use [Semantic Versioning](https://semver.org/spec/v2.0.0.html) from its first release.

## [Unreleased]

### Added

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
