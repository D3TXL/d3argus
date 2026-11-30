# ADR-0003: Review roles are tool-less model calls

- **Status:** accepted
- **Date:** 2026-11-30

## Context

Every file in an audited repository is attacker-controlled input, and anything a model reads can carry instructions. Agent frameworks typically give models tools: read a file, run a command, search the web, call another agent. Under prompt injection, each tool becomes a capability the attacker can use: reading `~/.ssh`, exfiltrating code through a URL, running a script.

Prompt injection cannot be reliably prevented with prompting alone.

## Decision

In v1, review roles have no tools. A role call takes bounded context selected by the orchestrator and returns structured output validated against a schema. Roles cannot read files, run commands, make network requests or invoke other roles. The pipeline is fixed in code; models do not decide what runs next.

## Consequences

- Injection is limited to influencing a role's opinion, which is bounded by evidence validation, independent review and deterministic scanners. See T-01 in the threat model.
- The orchestrator must select context well, since roles cannot fetch more on their own. This puts more weight on the context engine.
- Some cross-file reasoning that an exploring agent could do is out of reach. If a future version adds tool use, it needs its own ADR and threat model, with read-only, snapshot-scoped tools and no network.

## Alternatives considered

- **Tool-using agents with a sandbox:** a larger attack surface to get right in a first version, and harder to make reproducible.
- **Prompt-based defenses only:** not a security boundary.
