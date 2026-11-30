# Documentation

| Document | Contents |
| --- | --- |
| [Scope and limitations](scope-and-limitations.md) | What a static, evidence-first auditor can and cannot tell you |
| [Support matrix](support-matrix.md) | Planned stacks and control families, with their static limits |
| [Architecture overview](architecture/overview.md) | Components, audit lifecycle, repository layout, technology choices |
| [AI review](architecture/ai-review.md) | Review roles, providers, budgets, prompt-injection posture |
| [Verification](architecture/verification.md) | Evidence, adjudication, severity and confidence, release gate, benchmark |
| [Privacy](architecture/privacy.md) | Data classes, egress controls, offline enforcement per platform |
| [Finding model](architecture/finding-model.md) | The `finding/v1` schema |
| [Threat model](threat-model/auditor.md) | Assets, adversaries, trust boundaries and threats for the auditor itself |

## Architecture decision records

| ADR | Title | Status |
| --- | --- | --- |
| [0001](adr/0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](adr/0002-modular-monolith.md) | Modular monolith with one engine for every interface | Proposed |
| [0003](adr/0003-tool-less-review-roles.md) | Review roles are tool-less model calls | Proposed |
| [0004](adr/0004-evidence-gated-adjudication.md) | Evidence-gated adjudication and a release gate in code | Proposed |
| [0005](adr/0005-immutable-audit-snapshot.md) | Audit an immutable snapshot, not the live working tree | Proposed |
| [0006](adr/0006-thin-provider-adapters.md) | Thin HTTP provider adapters and a single egress point | Proposed |
| [0007](adr/0007-sast-engine-and-rule-licensing.md) | SAST engine and rule licensing | Proposed |
