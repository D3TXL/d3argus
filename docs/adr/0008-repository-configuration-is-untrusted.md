# ADR-0008: Configuration inside an audited repository is untrusted

- **Status:** accepted
- **Date:** 2026-11-30

## Context

Tools that read a configuration file from the repository they analyze are convenient: the project
can declare its own exclusions once. For a security auditor this is also an attack path. The
author of a malicious repository could ship a `.d3argus.yml` that excludes the directory holding
the backdoor, raises limits to exhaust resources, or points model traffic at their own server.

The original design (threat T-17) allowed in-repository configuration to narrow scope. Narrowing
scope is exactly how code gets hidden from an audit, so that was not safe enough.

## Decision

- An in-repository `.d3argus.yml` accepts only `version` and `scope.exclude`. Any other key, or any
  YAML feature outside the strict subset, makes d3argus ignore the whole file.
- It is read with the same link-refusing file access as any other repository file.
- It is **reported but not applied** by default. The user must set
  `scope.trust_repository_config: true` in their own configuration to apply it.
- Even when applied, it cannot remove manifests or lockfiles.
- Every manifest and report states whether such a file was found, whether it was applied, and
  which patterns it contained.

## Consequences

- Auditing an untrusted repository cannot be silently narrowed by that repository.
- Teams auditing their own code opt in once in their user or CI configuration.
- Future in-repository settings (for example context hints for reviewers) must be designed under
  the same rule: they may add information, never remove coverage or change policy.
