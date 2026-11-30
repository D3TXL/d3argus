# ADR-0009: SQLite through the standard library

- **Status:** accepted
- **Date:** 2026-11-30

## Context

The initial plan named SQLAlchemy and Alembic for persistence. The data d3argus stores is small and
simple: audits, their state transitions, and findings as validated JSON documents with a few
indexed columns. Every dependency is code that runs with access to audit results.

## Decision

Use Python's built-in `sqlite3` module behind a small storage class. The schema version lives in
`PRAGMA user_version`; migrations are plain SQL applied in order. A database written by a newer
version is refused rather than misread. The database file is created with mode `0600`.

## Consequences

- No ORM or migration framework to audit or keep updated.
- Queries are written by hand and covered by tests. If the schema grows to the point where that
  becomes error-prone, this decision should be revisited.
