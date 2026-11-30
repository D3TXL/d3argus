# ADR-0005: Audit an immutable snapshot, not the live working tree

- **Status:** proposed
- **Date:** 2026-11-30

## Context

An audit takes minutes. During that time the user may keep editing files, switch branches or pull. Evidence would then point at lines that no longer contain what they did. Running tools directly in the working copy also exposes them to repository-controlled git configuration (hooks, `fsmonitor`, diff and filter drivers).

## Decision

At the start of an audit, in-scope regular files are copied into a content-addressed audit workspace, with SHA-256 hashes, the commit id and the dirty state recorded in a manifest. All later stages, including scanners, read from the snapshot. Git history scanning runs on a fresh clone in a private temporary directory, never on the user's repository.

## Consequences

- Evidence always refers to exactly what was analyzed, and can be re-checked later from the manifest.
- Repository-local git configuration never applies to tools d3argus runs.
- Extra disk usage and copy time. Bounded by snapshot limits, reported in coverage, and cleaned up by retention.
- Incremental audits reuse unchanged files by hash.
