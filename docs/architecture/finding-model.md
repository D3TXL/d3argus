# Finding model

> **Status: draft, `finding/v1`.** The authoritative definition will be a versioned Pydantic model in `src/d3argus/schemas/`, with an exported JSON Schema. This page describes the intent.

Every scanner, role and import path produces findings in this one shape. Reports, SARIF export, the dashboard and cross-audit tracking all read from it.

## Fields

### Identity

| Field | Type | Notes |
| --- | --- | --- |
| `schema_version` | string | `finding/v1` |
| `finding_id` | UUID | Unique per finding per audit |
| `fingerprint` | string | Stable across line shifts; see [deduplication](verification.md#deduplication) |
| `scan_id` | UUID | The audit that produced it |
| `repository_revision` | object | Commit id, dirty flag, snapshot manifest hash |
| `root_cause_group` | string, optional | Groups instances that share a cause |

### Classification

| Field | Type | Notes |
| --- | --- | --- |
| `title` | string | Short, specific, no marketing language |
| `description` | string | Untrusted text; always rendered escaped |
| `category` | enum | e.g. `injection`, `access_control`, `tenant_isolation`, `secrets`, `supply_chain`, `misconfiguration`, `business_logic` |
| `kind` | enum | `vulnerability`, `logic_defect` or `hardening`; keeps security bugs apart from improvement advice |
| `cwe` | list | e.g. `CWE-639` |
| `owasp` | list | OWASP Top 10 references |
| `asvs` | list | ASVS requirement ids |
| `cve` | list | Only from advisory data, never from a model |

### Assessment

| Field | Type | Notes |
| --- | --- | --- |
| `severity` | enum | `critical`, `high`, `medium`, `low`, `info` |
| `confidence` | enum | `high`, `medium`, `low`; derived from evidence, not a probability |
| `cvss` | object, optional | `version: "4.0"`, `vector`, `score`, `status: computed / provisional / unavailable`, per-metric justification |
| `verification_status` | enum | `confirmed`, `probable`, `needs_review`, `rejected`, `not_applicable` |
| `reachability` | enum | `reachable`, `unreachable`, `unknown`, `not_assessed` |
| `requires_dynamic_validation` | bool | True when static analysis cannot settle the question |

### Evidence and location

| Field | Type | Notes |
| --- | --- | --- |
| `locations` | list | `{path, start_line, end_line, symbol}` |
| `evidence` | list | Typed items; see [evidence](verification.md#evidence) |
| `evidence_hashes` | list | SHA-256 of each normalized evidence span |
| `code_excerpt` | string | Redacted before storage |

### Analysis

| Field | Type | Notes |
| --- | --- | --- |
| `root_cause` | string | |
| `preconditions` | list | What must be true for this to be exploitable |
| `impact` | string | |
| `existing_mitigations` | list | Controls observed in code, with locations |
| `policy_assumptions` | list | Business rules assumed, for logic findings |
| `open_questions` | list | What a human needs to answer |

### Remediation

| Field | Type | Notes |
| --- | --- | --- |
| `remediation.beginner` | string | Plain-language explanation and fix |
| `remediation.professional` | string | Technical detail, references, trade-offs |
| `remediation.suggested_diff` | string, optional | For human review; never applied automatically |
| `remediation.acceptance_criteria` | list | How to check that the fix worked |
| `remediation.defensive_test` | string | Specification of a test that would catch a regression |
| `remediation.effort` | enum | `trivial`, `small`, `medium`, `large` |

### Provenance

| Field | Type | Notes |
| --- | --- | --- |
| `sources` | list | `{type: scanner, tool, version, rule}` or `{type: role, role_id, provider, model, prompt_version}` |
| `verification_history` | list | Every review and status change, with actor, reason and evidence |

### Lifecycle

| Field | Type | Notes |
| --- | --- | --- |
| `lifecycle_status` | enum | `new`, `open`, `fixed`, `reintroduced`, `accepted_risk`, `dismissed` |
| `first_seen`, `last_seen` | timestamp + scan id | |
| `risk_acceptance` | object, optional | `reason`, `accepted_by`, `accepted_at`, `scope`, `expires_at` |

A finding only moves to `fixed` after a new analysis of the changed code no longer reproduces it. A coding agent, or a person, saying "fixed" is not enough.

## Example

The data below is fictional.

```json
{
  "schema_version": "finding/v1",
  "finding_id": "5b0e4c8e-1f2a-4d7b-9a51-0c6f2b7e9d13",
  "fingerprint": "fp1:access_control:9c41e7a2",
  "title": "Invoice lookup is not scoped to the caller's organization",
  "category": "tenant_isolation",
  "kind": "vulnerability",
  "cwe": ["CWE-639"],
  "owasp": ["A01:2021"],
  "severity": "high",
  "confidence": "medium",
  "verification_status": "probable",
  "reachability": "reachable",
  "requires_dynamic_validation": false,
  "locations": [
    { "path": "app/api/invoices/[id]/route.ts", "start_line": 14, "end_line": 19, "symbol": "GET" }
  ],
  "preconditions": ["Caller is authenticated as any user"],
  "existing_mitigations": [
    { "control": "Session required by middleware", "path": "middleware.ts", "line": 8 }
  ],
  "open_questions": ["Is there a database-level row policy on the invoices table?"],
  "sources": [
    { "type": "role", "role_id": "BLUE-02", "provider": "anthropic", "model": "<model id>", "prompt_version": "blue-02@3" }
  ],
  "verification_history": [
    { "step": "evidence_validation", "result": "passed" },
    { "step": "independent_review", "provider": "openai", "result": "upheld", "note": "No organization filter in query or caller chain" },
    { "step": "adjudication", "result": "probable", "reason": "Row-level policy not visible in repository" }
  ]
}
```
