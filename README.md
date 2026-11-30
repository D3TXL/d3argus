<div align="center">

<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/assets/banner-dark.svg">
  <source media="(prefers-color-scheme: light)" srcset=".github/assets/banner-light.svg">
  <img alt="d3argus: evidence-first security audits for your codebase" src=".github/assets/banner-dark.svg" width="100%">
</picture>

<br>
<br>

[![CI](https://img.shields.io/github/actions/workflow/status/D3TXL/d3argus/ci.yml?branch=main&style=flat-square&label=CI)](https://github.com/D3TXL/d3argus/actions/workflows/ci.yml)
[![Status](https://img.shields.io/badge/status-pre--alpha-F59E0B?style=flat-square)](ROADMAP.md)
[![License: MIT](https://img.shields.io/badge/license-MIT-10B981?style=flat-square)](LICENSE)
[![Python](https://img.shields.io/badge/python-3.12%2B-3B82F6?style=flat-square&logo=python&logoColor=white)](docs/architecture/overview.md#technology-choices)
[![Local-first](https://img.shields.io/badge/local--first-no_telemetry-8B5CF6?style=flat-square)](docs/architecture/privacy.md)

[Architecture](docs/architecture/overview.md) · [Threat model](docs/threat-model/auditor.md) · [Limitations](docs/scope-and-limitations.md) · [Roadmap](ROADMAP.md) · [Security](SECURITY.md)

</div>

<br>

> [!IMPORTANT]
> **d3argus is pre-alpha.** Deterministic audits work today: secrets (including git history), vulnerable dependencies, dangerous code patterns, configuration issues and a map of every route with its guards, with verified evidence and a release verdict. So does a desktop app to run audits, watch every analyzer work live, explore results and chat about them with a local or cloud model. AI review roles come next; see the [roadmap](ROADMAP.md).
> [Design feedback](https://github.com/D3TXL/d3argus/issues/new?template=design_feedback.yml) is very welcome.

## What it is

d3argus is an open-source, self-hosted security auditor for application code. Point it at a repository you are authorized to review and it will:

- **map the application**: routes, middleware, data access, external services and trust boundaries;
- **run established scanners** for secrets, vulnerable dependencies, misconfiguration and dangerous code patterns;
- **optionally bring in independent AI reviewers**, ideally from different providers, to look for what scanners miss (broken authorization, tenant isolation, business logic) and to argue against each other's findings;
- **check every claim against the exact code it audited** before it reaches the report;
- **explain each issue twice**, once for beginners and once for professionals, with a fix and a way to verify the fix.

It runs on your machine, with your keys and your choice of providers. With no AI provider configured, it still works as a deterministic scanner pipeline.

## Why

Small teams, solo founders and people building fast with AI coding tools ship code that never gets a security review. Scanners on their own are noisy and blind to logic flaws. A chatbot on its own makes confident claims that nobody can check.

d3argus combines the two and treats every model output as a claim that has to earn its place in the report.

## How it works

```mermaid
flowchart LR
    S[Snapshot<br/>read-only, hashed] --> C[Context<br/>routes, auth, data flows]
    C --> T[Scanners<br/>secrets, deps, config, SAST]
    C --> B[Blue review<br/>find issues]
    C --> R[Red review<br/>independent pass]
    T --> V[Verification<br/>evidence checked in code]
    B --> V
    R --> V
    V --> G[Release gate<br/>verdict computed in code]
    G --> O[Reports<br/>MD, HTML, JSON, SARIF]

    classDef blue stroke:#3B82F6,stroke-width:2px
    classDef red stroke:#EF4444,stroke-width:2px
    classDef violet stroke:#8B5CF6,stroke-width:2px
    classDef green stroke:#10B981,stroke-width:2px
    class B blue
    class R red
    class V,G violet
    class O green
```

1. **Snapshot.** In-scope files are copied and hashed, so every piece of evidence points to exactly what was analyzed. Git history is read from a sanitized clone, never from your working copy.
2. **Context.** Routes, middleware chains, handlers and queries are parsed into a component graph, so reviews can follow a request across files.
3. **Scanners and reviewers.** Established tools run in a restricted subprocess. AI roles receive minimal, redacted context, have no tools of their own, and Red works without seeing Blue's conclusions.
4. **Verification.** Cited files, lines and quotes are checked in code. An independent reviewer tries to refute each finding. Final status is assigned by rules, not by a vote.
5. **Verdict.** The release gate is deterministic, and no model can override it.

| Verdict | Meaning |
| --- | --- |
| `BLOCKED` | A confirmed finding at or above the blocking threshold |
| `INSUFFICIENT COVERAGE` | Required checks failed or were skipped, so the audit cannot vouch for what it did not see |
| `REVIEW REQUIRED` | High-impact findings are probable but not confirmed; a human needs to decide |
| `CONDITIONAL PASS` | Nothing blocking was found within this audit's scope. Not a certification. |

## Principles

| Principle | In practice |
| --- | --- |
| **Evidence first, AI second** | A model's answer is a claim. Cited lines are validated against the snapshot, and model agreement is never enough on its own. |
| **Models review, they do not act** | Review roles have no file access, no shell and no network. Instructions injected into audited code have nothing to drive. |
| **Local-first, bring your own key** | Nothing leaves your machine without a transfer preview. Secrets are redacted at the last step before the network. No telemetry, no accounts. |
| **Honest about uncertainty** | Severity and confidence are separate. Unverifiable critical issues stay visible as *needs review*. Rejected findings keep their reasons. |
| **Provider-independent** | Anthropic and OpenAI first, then Gemini and local models. Roles map to models in your config, and review diversity is reported, not assumed. |

## Try it

Requires Python 3.12 or later and [uv](https://docs.astral.sh/uv/).

```console
$ uv tool install git+https://github.com/D3TXL/d3argus
$ d3argus doctor                                        # which scanners are installed
$ d3argus scan ./my-app --dry-run                       # what would be covered; reads, never sends
$ d3argus routes ./my-app --authorized                  # every route, its guards and data access
$ d3argus scan ./my-app --authorized --update-advisories
$ d3argus app                                           # the same, in a desktop app with chat
```

<p align="center">
  <img src="docs/assets/routes-demo.svg" alt="d3argus routes on a sample Next.js and FastAPI app: nine routes with their guards, data access and handlers; four have no guard" width="100%">
</p>

<p align="center">
  <img src="docs/assets/audit-demo.svg" alt="d3argus auditing a sample app: findings across secrets, dependencies, code, configuration and access control, verdict BLOCKED" width="100%">
</p>

Both ran against a small sample app seeded with problems. The [context engine](docs/architecture/context.md) behind `routes` parses the code without running it, and its gaps (an admin route with no guard, a webhook without signature verification, a record loaded by id with no owner filter) become review items in the audit. Install [Gitleaks](https://github.com/gitleaks/gitleaks), [OSV-Scanner](https://github.com/google/osv-scanner), [Semgrep CE](https://github.com/semgrep/semgrep) or [Opengrep](https://github.com/opengrep/opengrep), and optionally [Trivy](https://github.com/aquasecurity/trivy); `d3argus doctor` tells you what it found. See [scanners and rules](docs/scanners.md), the [CLI reference](docs/cli.md) and [configuration](docs/configuration.md).

## Desktop app

`d3argus app` opens d3argus in its own window (a native macOS, Windows or Linux web view, no browser
tab), and `packaging/macos/build.sh` turns it into a `d3argus.app` for the Dock. `d3argus dashboard`
serves the same interface to a browser. Both run on 127.0.0.1 only.

<p align="center">
  <img src="docs/assets/app-command-center.png" alt="The d3argus Command Center for a sample app: a status strip with verdict BLOCKED, 21 findings, 9 routes and 4 without a guard; a live feed ticker; the analyzers with their run times; findings by class; a rotating hourglass of light carrying one glowing node per finding and one tick per route; the finding ladder from F1 down; severity bars; routes by prefix; scanner run times; and the operations log" width="100%">
</p>

- **Command Center.** The whole audit on one screen: every analyzer and its run time, findings by
  class and severity, the finding ladder, the attack surface by route prefix and the operations log.
  Every number, bar and node comes from the audit; the animation only shows that work is happening.
- **Live operations.** While an audit runs, each analyzer reports as it works: what it is doing,
  how long it has taken, the routes and findings it turns up, in a live console.
- **Chat about an audit** with a model you choose: local through
  [LM Studio](https://lmstudio.ai) or [Ollama](https://ollama.com), which d3argus lists, loads with
  a context window sized to the audit, and can start for you, or Anthropic and OpenAI with an API key
  kept in your OS keychain. Before anything goes to a cloud provider, you see exactly what will be
  sent.

<p align="center">
  <img src="docs/assets/app-live-audit.png" alt="An audit running in the app: Collector, Recon, Cartographer, Archivist and Secrets are complete, Supply chain is engaged, Code, Infra, Verifier and Gate are on standby; a radar with the findings found so far; and the operations log" width="49%">
  <img src="docs/assets/app-chat.png" alt="The chat answering what to fix first with Qwen3 30B running locally in LM Studio: it cites F1 and F15, shows the fix as code blocks with copy buttons, and reports 4,622 tokens in and 539 out. The answer stays on the computer." width="49%">
</p>

The model has no tools: it reads a masked summary of the audit and cannot open files or run anything.
See the [app guide](docs/dashboard.md) for what leaves the machine and how the local server is
protected.

## Planned interface

> These commands describe the target design and arrive with the [roadmap](ROADMAP.md).

```console
$ d3argus scan ./my-app --dry-run                  # files, destinations and estimated cost; sends nothing
$ d3argus scan ./my-app --profile standard --budget-usd 5
$ d3argus scan ./my-app --offline                  # scanners only, no network
$ d3argus report <scan-id> --format sarif
```

v1 targets JavaScript and TypeScript, Node.js, Next.js, React, Python, FastAPI, Prisma, PostgreSQL migrations, Docker and GitHub Actions. The [support matrix](docs/support-matrix.md) explains what each entry will cover and what static analysis cannot see.

## What it will not do

- **Attack anything.** v1 sends no requests to running services, runs no exploit code and scans no networks.
- **Execute the code it audits.** No dependency installs, no scripts, no tests, no git hooks.
- **Change your repository.** Fixes are proposed as diffs for you to review and apply.
- **Promise completeness.** A report with no findings means nothing was found within its scope, coverage and budget.

## Roadmap

| Phase | Scope | Status |
| :---: | --- | --- |
| 0 | Architecture and threat model | Done |
| 1 | Secure foundation: config, schemas, workspace isolation, CLI | Done |
| 2 | Deterministic scanning: secrets, dependencies, SAST, configuration | Done |
| 3 | Context engine: routes, guards and data access | Done |
| 4 | Security Command Center: desktop app, live audits, chat about audits, local and cloud models | **In progress** |
| 5–6 | AI review: Blue, Red and Purple teams | Planned |
| 7 | Risk assessment and remediation | Planned |
| 8–10 | Extended coverage, hardening and benchmark, release | Planned |

Each phase has explicit exit criteria. See the full [roadmap](ROADMAP.md).

## Documentation

| Document | Contents |
| --- | --- |
| [CLI reference](docs/cli.md) | Commands, options and exit codes available today |
| [Scanners and rules](docs/scanners.md) | How each tool is run, history scanning, rule catalog |
| [Configuration](docs/configuration.md) | Files, keys, glob rules, and why repository config is untrusted |
| [Architecture overview](docs/architecture/overview.md) | Components, audit lifecycle, repository layout, technology choices |
| [Context engine](docs/architecture/context.md) | Routes, guards and data access, review checks, measured accuracy and limits |
| [Desktop app](docs/dashboard.md) | The app, Command Center, chat, models, what leaves the machine, security model |
| [AI review](docs/architecture/ai-review.md) | Roles, providers, budgets, prompt-injection posture |
| [Verification](docs/architecture/verification.md) | Evidence, adjudication, CVSS, release gate, benchmark |
| [Privacy](docs/architecture/privacy.md) | What leaves the machine, redaction, offline mode per platform |
| [Finding model](docs/architecture/finding-model.md) | The `finding/v1` schema |
| [Threat model](docs/threat-model/auditor.md) | The auditor as an attack surface |
| [Decision records](docs/adr/) | Why things are the way they are |

## Contributing

Design review, threat ideas and realistic test cases are the most valuable contributions at this stage. Read [CONTRIBUTING](CONTRIBUTING.md) to get started. Please report vulnerabilities privately as described in [SECURITY](SECURITY.md).

## The name

Argus Panoptes was the hundred-eyed watchman of Greek myth. d3argus follows the same idea: many independent eyes, none of them trusted alone.

## License

[MIT](LICENSE). Third-party scanners are invoked as separate programs under their own licenses and are not redistributed.
