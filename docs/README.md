# Documentation

| Document | Contents |
| --- | --- |
| [CLI reference](cli.md) | Commands, options and exit codes available today |
| [Dashboard](dashboard.md) | The local app: pages, chat, models, where data goes, security model |
| [Configuration](configuration.md) | Configuration files, keys and restrictions |
| [Scanners and rules](scanners.md) | How each tool is run, history scanning, and the rule catalog |
| [Scope and limitations](scope-and-limitations.md) | What a static, evidence-first auditor can and cannot tell you |
| [Support matrix](support-matrix.md) | Planned stacks and control families, with their static limits |
| [Architecture overview](architecture/overview.md) | Components, audit lifecycle, repository layout, technology choices |
| [Context engine](architecture/context.md) | Routes, guards and data access recovered from the code, review checks, accuracy and limits |
| [AI review](architecture/ai-review.md) | Review roles, providers, budgets, prompt-injection posture |
| [Verification](architecture/verification.md) | Evidence, adjudication, severity and confidence, release gate, benchmark |
| [Privacy](architecture/privacy.md) | Data classes, egress controls, offline enforcement per platform |
| [Finding model](architecture/finding-model.md) | The `finding/v1` schema |
| [Threat model](threat-model/auditor.md) | Assets, adversaries, trust boundaries and threats for the auditor itself |

## Architecture decision records

| ADR | Title | Status |
| --- | --- | --- |
| [0001](adr/0001-record-architecture-decisions.md) | Record architecture decisions | Accepted |
| [0002](adr/0002-modular-monolith.md) | Modular monolith with one engine for every interface | Accepted |
| [0003](adr/0003-tool-less-review-roles.md) | Review roles are tool-less model calls | Accepted |
| [0004](adr/0004-evidence-gated-adjudication.md) | Evidence-gated adjudication and a release gate in code | Accepted |
| [0005](adr/0005-immutable-audit-snapshot.md) | Audit an immutable snapshot, not the live working tree | Accepted |
| [0006](adr/0006-thin-provider-adapters.md) | Thin HTTP provider adapters and a single egress point | Accepted |
| [0007](adr/0007-sast-engine-and-rule-licensing.md) | SAST engine and rule licensing | Accepted |
| [0008](adr/0008-repository-configuration-is-untrusted.md) | Configuration inside an audited repository is untrusted | Accepted |
| [0009](adr/0009-standard-library-sqlite.md) | SQLite through the standard library | Accepted |
