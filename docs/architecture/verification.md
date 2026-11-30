# Verification and adjudication

> **Status: proposed.** Target design for v1.

A model's answer is not evidence. Two models agreeing is not evidence either: their training data overlaps and their mistakes correlate. d3argus confirms findings by checking claims against the code it actually audited, and by asking an independent reviewer to try to refute them.

## Evidence

Every finding carries one or more evidence items, each pinned to the audit snapshot.

| Kind | Content | Can confirm alone |
| --- | --- | --- |
| `code_span` | Path, line range, quoted lines, SHA-256 of the normalized lines | With independent review |
| `scanner_result` | Tool, tool version, rule id, hash of the raw result | Yes, for high-precision rules |
| `dependency` | Ecosystem, package, resolved version, lockfile location, advisory id, advisory source and database date | Yes, for "this version is affected" |
| `config` | File and key path, e.g. `docker-compose.yml: services.api.privileged` | Yes, for "this is configured" |
| `absence` | A control that was expected and not found, with the places that were searched | No |

An `absence` claim such as "no ownership check between this route and this query" is weaker by nature. It can raise a finding to *Probable* but never to *Confirmed* on its own.

Claims are scoped. A vulnerable dependency can be confirmed as *present and affected* while its reachability stays `unknown`. Those are separate fields, and the report never merges them into one sentence.

## Evidence validation (PURPLE-01)

These checks are plain code:

- The path exists in the snapshot and is in scope.
- The line range is valid for that file.
- The quoted lines match the snapshot at that range after whitespace normalization. If they match elsewhere in the file, the finding is relocated and the relocation is recorded.
- Identifiers named in the claim appear in the cited spans.
- Rule ids exist in the ruleset version that ran.
- Advisory ids exist in the local advisory database, and the affected range covers the resolved version.

A finding that fails validation becomes **Rejected (invalid evidence)**. It stays in the record with the reason.

## Adjudication

The final status is computed by rules in code. There is no majority vote.

```mermaid
flowchart TD
    A[Candidate finding] --> B{Evidence valid?}
    B -- no --> R[Rejected: invalid evidence]
    B -- yes --> C{Refuted with<br/>valid counter-evidence?}
    C -- yes --> R2[Rejected: refuted]
    C -- no --> N{Control applies<br/>to this context?}
    N -- no --> NA[Not applicable]
    N -- yes --> D{Depends on business policy<br/>or reviewers disagree?}
    D -- yes --> NR[Needs review]
    D -- no --> E{Deterministic high-precision source,<br/>or independent review upheld<br/>with preconditions visible in code?}
    E -- yes --> CF[Confirmed]
    E -- no --> P[Probable]
```

| Status | Rule |
| --- | --- |
| **Confirmed** | Valid evidence, and either a high-precision deterministic source, or an independent reviewer upheld it and every precondition is observable in the code. |
| **Probable** | Valid evidence, but some preconditions are not visible, or no independent review was possible (single-model setups). |
| **Needs review** | Depends on business policy the code does not state, reviewers disagree, or the claim rests on `absence` evidence. |
| **Rejected** | Evidence failed validation, or a reviewer refuted it with counter-evidence that itself passed validation. A bare "this looks fine" does not reject anything. |
| **Not applicable** | The control does not apply here, with the reason stated. Example: CSRF on an API that only accepts bearer tokens. |

Two rules matter more than the rest:

- **Critical findings do not disappear.** A critical candidate that cannot be confirmed stays in the report as *Needs review*, at the top.
- **Nothing is deleted.** Rejected findings keep their history and the reason, and are available in every export.

## Severity, confidence and CVSS

Severity and confidence are separate fields. A potentially critical issue can have low confidence, and the report shows both.

- **Severity** (`critical`, `high`, `medium`, `low`, `info`) comes from a per-category rubric and the stated impact.
- **Confidence** (`high`, `medium`, `low`) is derived from the evidence kinds and verification outcomes. It is not the model's self-assessment and it is not a probability. Percentages will not be shown until they are calibrated against the benchmark.
- **CVSS 4.0** is calculated deterministically from a vector, and only when every base metric has a written justification. Otherwise the score is `null` and marked `provisional` or `unavailable`. Threat and environmental metrics depend on the deployment, which a static audit cannot see, so they are left unset and the report says why.

## Deduplication

The fingerprint is a hash of category, rule or claim key, file path, enclosing symbol, and the normalized tokens around the anchor. Line numbers are not part of it, so findings survive code moving up or down.

Instances that share a root cause, for example the same unsafe helper called from five routes, are grouped under one root-cause entry while each instance is kept. Different issues in the same file are never merged just because they share a file.

## Release gate

The production readiness verdict is evaluated in order, in code:

1. Any **Confirmed** finding at or above `block_threshold` (default: high) → **BLOCKED**
2. Required coverage not met (a required scanner failed or is missing, stages were skipped, or the budget ran out before high-priority areas) → **INSUFFICIENT COVERAGE**
3. Any **Probable** or **Needs review** finding at or above `review_threshold` (default: high) → **REVIEW REQUIRED**
4. Otherwise → **CONDITIONAL PASS**

Accepted risks that have not expired are excluded from steps 1 and 3 and listed separately. The CISO role explains the verdict and recommends priorities; it cannot override it.

Every report that says CONDITIONAL PASS also says: *no blocking issues were found within the scope and limits of this audit. This is not a security certification.*

## Measuring it

The multi-model design is a hypothesis until it is measured. The benchmark compares four configurations on the same labeled corpus:

1. Deterministic scanners only
2. Scanners plus a single model
3. Scanners plus specialized roles on multiple models
4. The full pipeline, including independent review and adjudication

Metrics per category: precision, recall, F1, evidence validity rate, cost per audit, cost per true positive, wall-clock time, and run-to-run stability (overlap of fingerprints across repeated runs).

The corpus contains small applications per supported stack with intentional vulnerabilities, secure twins of the same code, known false-positive traps, multi-file authorization flaws, tenant isolation cases, comments containing injection attempts, and synthetic secrets. To avoid grading our own homework, it will also include third-party vulnerable applications with independent labels where their licenses allow it, and a held-out set.

Results are published with the corpus version, tool versions, model ids and dates. Until those numbers exist, the project makes no claim that configurations 3 or 4 beat 1 or 2.
