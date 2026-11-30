# Privacy and data handling

> **Status: partly implemented.** The [dashboard chat](../dashboard.md#chat) already goes through the egress client, masking, transfer preview and ledger described here. AI review roles use the same path from Phase 5; until then, the rest of this page is the target design.

Local-first is not the same as offline. If you configure a remote LLM provider, parts of your code leave your machine. d3argus makes that explicit, minimal and auditable. It does not make it go away.

## What leaves the machine

| Mode | Source code | Findings | Network |
| --- | --- | --- | --- |
| Deterministic (no providers) | Never | Never | Only commands you run explicitly: advisory database updates, tool installs |
| `--offline` | Never | Never | None attempted. See the enforcement limits below. |
| With providers | Redacted context slices for the roles that run | Candidate findings sent to the reviewer role | Configured provider endpoints only |
| Chat in the app, local model | Masked code excerpts already in the audit's findings | The audit summary | LM Studio or Ollama on a loopback address only |
| Dashboard chat, cloud model | Masked code excerpts already in the audit's findings | The audit summary, after you accept its preview | `api.anthropic.com` or `api.openai.com` only |

There is no telemetry, no crash reporting and no update check unless you invoke one. Advisory databases are only downloaded when you pass `--update-advisories` (or enable `scanners.update_advisories`).

## Data classes

| Data | Where it lives | Protection |
| --- | --- | --- |
| Audited source code | Your repository; a snapshot in the audit workspace | Read-only access, user-only permissions, deleted on retention expiry |
| Secrets found in code | Findings | Masked value plus a keyed hash (HMAC with a per-install key from the OS keychain) so the same secret can be tracked across audits without storing it or making it brute-forceable from a plain hash |
| Personal data in code or fixtures | Snapshot, context slices | Configurable pattern-based redaction before egress |
| Provider API keys | OS keychain, or environment variables in CI | Never logged, never written to config files by d3argus, never sent to the browser |
| Findings and reports | Local database, export files | An unpublished vulnerability list is sensitive. Reports are marked confidential by default and can exclude code snippets. |
| Transfer ledger | Local database | Destination, role, byte count, token count and payload hash for every request. Payloads themselves are not stored unless debug capture is enabled. |

## Controls

**Minimization.** The context engine sends a role the functions and configuration it needs, not whole files and never the whole repository.

**Redaction at the egress boundary.** Every outgoing request passes through the redactor inside the egress guard, the last step before the network. Matches from this audit's secret scan, built-in detectors (private keys, connection strings, high-entropy values in assignments) and user-defined patterns are replaced with typed placeholders such as `[REDACTED:aws-access-key:3f9a]`. Because redaction sits in the egress guard, no code path can send data around it.

Limitation: secret formats nobody has a pattern for can slip through. Redaction lowers the risk; it does not remove it.

**Transfer preview.** Before the first outbound request of an audit, d3argus shows which files contribute context, how many bytes and approximate tokens, which destinations, and how many values were redacted. You confirm interactively, or pre-authorize a policy for CI:

```yaml
# illustrative
egress:
  allow: [anthropic, openai]
  max_bytes_per_audit: 2_000_000
  never_send:
    - "**/migrations/**"
    - "**/*.pem"
```

**Destination allowlist.** Allowed destinations come only from user configuration. Configuration files inside the audited repository can narrow what is sent; they can never add a destination. There is no automatic failover to an unapproved provider.

**Retention.** The snapshot copy of your files, the history clone and raw scanner output are deleted at the end of every audit by default; set `retention.keep_snapshots` to keep snapshots. Findings and reports stay in the local database until you run `d3argus purge`.

## Offline enforcement, per platform

`--offline` is enforced at three levels, and the guarantees differ by platform:

1. **The egress guard** refuses every request. This covers all d3argus code.
2. **Scanner flags** select local databases and disable updates, e.g. OSV-Scanner's offline mode and Trivy's skip-update options.
3. **OS isolation of scanner processes**, where available. On Linux, scanners can run in a separate network namespace when unprivileged user namespaces are enabled. Container mode (`--network none`, read-only mount) works wherever Docker or Podman is installed. macOS and Windows have no portable unprivileged way to deny network access to a child process, so without container mode, offline mode there relies on levels 1 and 2.

Every report states which levels were active. d3argus does not claim guaranteed isolation where the platform cannot provide it.

## Provider policies

What happens to data after it reaches a provider is governed by that provider's terms, not by d3argus. The documentation will link each supported provider's data retention and training policies. For sensitive code, use a provider agreement with zero data retention, or run a local model.
