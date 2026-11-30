# AI review: roles and providers

> **Status: proposed.** Target design for v1.

A model in d3argus is a reviewer. It is not an oracle, and it is not an operator.

## Roles, not autonomous agents

Every "agent" in d3argus is a **review role**: a versioned prompt template, an input contract that defines which context slices it receives, and an output schema. Calling a role is a single model request, or a short fixed sequence of them.

Roles have no tools. They cannot read files, run commands, fetch URLs or call other roles. The orchestrator decides what each role sees ([ADR-0003](../adr/0003-tool-less-review-roles.md)).

The reason is prompt injection. A hostile repository can put instructions anywhere: comments, READMEs, `AGENTS.md`, test data, even string literals. If the model reading that text cannot act, the worst it can do is produce a wrong opinion or miss something. Wrong opinions are caught or bounded by verification. Misses are bounded by deterministic scanners and independent review. The model has no channel to exfiltrate data, execute code or change policy, because no such channel exists.

## Role catalogue

Roles are enabled per audit by the orchestrator based on the profile and on what the inventory found. A repository without payment code does not get a payments review.

| ID | Role | Runs when | Sees | Produces |
| --- | --- | --- | --- | --- |
| BLUE-01 | Application Security Analyst | Standard and above | Handlers, data flows from the component graph, SAST hits | Candidate findings |
| BLUE-02 | Identity and Access | Auth or route-guard code present | Auth modules, middleware chains, route-to-guard map | Candidate findings, authorization matrix hypotheses |
| BLUE-03 | Data Security and Privacy | Secret or personal-data signals | Masked secret hits, data models, logging and response shaping | Candidate findings |
| BLUE-04 | Supply Chain | Dependency or CI findings exist | OSV results, manifests, lockfiles, CI workflows | Prioritization and reachability notes |
| BLUE-05 | Infrastructure | Dockerfile, Compose, CI or deploy config present | Trivy results and configuration files | Candidate findings |
| BLUE-06 | SaaS and Business Logic | Tenant, payment, booking or webhook signals | Tenant model, scoped queries, payment and webhook handlers | Candidate findings with explicit policy assumptions |
| BLUE-07 | Secure Architecture | Deep profile | Component graph summary | Architectural observations, not findings by default |
| RED-01 | Adversarial Application Reviewer | Standard (selective), Deep | Same slices as Blue, without Blue output | Independent candidates |
| RED-02 | Authorization and Business Logic | Deep | Authorization map, tenant model | Independent candidates |
| RED-03 | Attack Path Analyst | Deep | Adjudicated findings and the component graph | Risk graph with every edge marked verified or hypothetical |
| RED-04 | Exploitability Reviewer | Standard and above | One candidate with its evidence and context | Preconditions, blocking controls, false-positive arguments |
| PURPLE-01 | Evidence Validator | Always | n/a | **Code, not a model.** See [verification](verification.md). |
| PURPLE-02 | Independent Reviewer | Standard and above | Candidate, evidence and context, without the author's reasoning | Uphold, refute with evidence, or insufficient |
| PURPLE-03 | Deduplication | Always | n/a | Fingerprint grouping in code. A model may only *propose* merges of near-duplicates; merges are recorded and reversible. |
| PURPLE-04 | Final Adjudicator | Always | n/a | **Code, not a model.** Rules in [verification](verification.md#adjudication). |
| CISO | Risk summary | Any provider configured | Adjudicated findings, coverage, accepted risks | Executive summary and priorities. Cannot change the release verdict. |

### Rollout order

Sixteen roles is a lot to justify. Secrets, known-vulnerable dependencies and infrastructure misconfiguration are already covered well by deterministic tools; a model adds explanation there, not detection. The first AI phase therefore implements **BLUE-01, BLUE-02, BLUE-06 and RED-04**, which target the areas where static tools are weakest: authorization, tenant isolation and business logic. Further roles are added when the [benchmark](verification.md#measuring-it) shows they improve results enough to justify their cost.

## Output contract

Every role returns JSON validated against a Pydantic schema. A candidate finding must include:

- `evidence`: one or more `{path, start_line, end_line, quote}` references into the audit snapshot.
- `claim_type`: `fact` (directly visible in the cited code) or `hypothesis` (depends on something not visible).
- `preconditions`, `compensating_controls_seen` and `open_questions`.
- `policy_assumptions` for business-logic findings, e.g. *"assumes members of one organization must not read another organization's invoices"*.

Invalid output gets one repair attempt that includes the validation error. If that also fails, the task is recorded as failed and the coverage report says so. Nothing is silently dropped.

Free text from a model is stored as untrusted data and rendered escaped everywhere.

## Providers

A single interface, `Provider.complete(request) -> response`, covers every vendor. Requests carry the model id, output schema, token limits, timeout and sampling settings. Responses carry content, reported usage, the model version the API says it used, latency and the provider's request id.

The engine contains no model names. Models are assigned to roles in user configuration:

```yaml
# ~/.config/d3argus/config.yml (illustrative)
providers:
  anthropic:
    api_key: keyring:d3argus/anthropic
  openai:
    api_key: keyring:d3argus/openai

roles:
  blue:     { provider: anthropic, model: "<model id>" }
  red:      { provider: openai,    model: "<model id>" }
  reviewer: { provider: openai,    model: "<model id>" }
  ciso:     { provider: anthropic, model: "<model id>" }

budget:
  per_audit_usd: 5.00
  per_request_max_output_tokens: 4096
```

Gemini, Ollama and OpenAI-compatible endpoints follow later. Before a local or compatible endpoint can be assigned to a role, its capabilities are probed: structured output support, context window, refusal behavior.

### Diversity is reported, not assumed

Every audit records its review diversity level:

| Level | Meaning |
| --- | --- |
| `none` | Deterministic only. No model was used. |
| `single-model` | One model did authoring and review. |
| `single-provider` | Different models from the same vendor. |
| `cross-provider` | Independent review used a different vendor than the author. |

When "independent review" was done by the same model that wrote the finding, the report says exactly that.

### Failure handling

- Retries are bounded (two by default) and only for rate limits, timeouts and server errors.
- There is no silent failover. If a provider is down, its tasks fail. Moving work to another provider requires that destination to be authorized for this audit.
- Refusals are recorded as task outcomes. d3argus does not rephrase prompts to get around a provider's safeguards.

### Cost

Costs are computed from reported token usage and a price table in user configuration, because prices change and the engine should not pretend to know them. Reports distinguish **reported** cost (from API usage) from **estimated** cost (pre-flight).

Responses are cached locally, keyed by role template version, model id, context hash and schema version. Cache files are user-readable only, the cache can be disabled, and cache hits are labeled in reports.

## Budgets

Budgets are hierarchical: per audit, per role, per request.

Before each request the orchestrator reserves `input tokens + max output tokens` at the configured price. If the reservation would exceed any remaining budget, the task is skipped and recorded as `budget_exhausted`. After the call, the reservation is reconciled against reported usage.

The Deep profile has a default cap like every other profile. `--dry-run` shows the transfer preview and cost estimate without sending anything.

## Prompt injection

Repository content is placed in clearly delimited data blocks, with per-request random delimiters, and the system prompt tells the model to treat it as data. This lowers the success rate of injection. **It is not relied on as a control.**

The controls that do not depend on the model cooperating:

1. Roles have no tools and no side effects.
2. Output must validate against a schema; anything else is discarded and logged.
3. Every cited line is checked against the snapshot in code.
4. Independent review, preferably by a second vendor.
5. The release verdict is computed in code.
6. All model and repository text is escaped when rendered.

d3argus also flags text in the repository that looks like instructions aimed at AI systems ("ignore previous instructions", "as an AI auditor you must…") as an informational finding. It is a useful signal on its own.

The residual risk is **suppression**: injected text can make a model overlook or downplay a real issue. Scanners, Red's independent pass and a second vendor reduce that risk; they do not remove it. See [T-01](../threat-model/auditor.md#threats).
