# Scanners and rules

d3argus runs established tools as isolated subprocesses against the audit snapshot, never against
your working copy, and turns their output into [`finding/v1`](architecture/finding-model.md)
findings. Tools are not bundled: install them yourself and `d3argus doctor` will find them.

| Scanner | Finds | Tested with | License | Network |
| --- | --- | --- | --- | --- |
| [Gitleaks](https://github.com/gitleaks/gitleaks) | Secrets in files and in git history | 8.30.1 | MIT | None |
| [OSV-Scanner](https://github.com/google/osv-scanner) | Known-vulnerable dependencies in lockfiles | 2.4.0 | Apache-2.0 | None by default; `--update-advisories` downloads the OSV database |
| SAST: [Opengrep](https://github.com/opengrep/opengrep) or [Semgrep CE](https://github.com/semgrep/semgrep) | Dangerous code patterns, using d3argus's own rules | Semgrep CE 1.168.0 | LGPL-2.1 | None (metrics and version checks are disabled) |
| [Trivy](https://github.com/aquasecurity/trivy) | Dockerfile and infrastructure-as-code misconfiguration | 0.76.2 | Apache-2.0 | None (`--skip-check-update`, embedded checks) |

By default Gitleaks, OSV-Scanner and the SAST engine are **required**: if one is missing or fails,
the verdict is INSUFFICIENT COVERAGE instead of a pass. Trivy is enabled but optional. Both lists
are configurable under `scanners` in the [configuration](configuration.md).

## How each tool is run

Every tool runs through the same [runner](../src/d3argus/scanners/runner.py):

* an argument vector, never a shell;
* a working directory inside the audit's private work area;
* an environment with nothing from your shell except `PATH` and locale: no API keys, cloud
  credentials or tokens, and a private `HOME` and `TMPDIR`;
* a wall-clock timeout that kills the whole process group, capped output, and on POSIX no core
  dumps, a CPU-time limit and a file-size limit.

Every path a tool reports is re-validated against the snapshot. Results that point anywhere else
are dropped and reported as notes ([T-04](threat-model/auditor.md#threats)). Code evidence is read
from the snapshot, not from the tool, and redacted before storage.

### Gitleaks

`gitleaks dir` scans the snapshot. Its report is read from standard output, so plaintext secrets
never touch the disk. Each secret is replaced in all stored text by a mask such as
`ghp_…[40 chars]`, and identified across audits by an HMAC keyed with a random per-install key.

When `scanners.scan_history` is on and the root is a git repository, `gitleaks git` scans a
**sanitized clone** (see [history scanning](#history-scanning)). Secrets that exist only in history
are reported as such.

Matches from the generic `generic-api-key` rule are reported as *probable*; specific formats such as
GitHub, Stripe or AWS keys are *confirmed*.

### OSV-Scanner

Runs with `--offline-vulnerabilities` against a local database in d3argus's cache directory. The
first time, or to refresh it, pass `--update-advisories`; this is the only network access d3argus
performs, and only when you ask. The database date is recorded in every report.

A dependency finding means the resolved version falls inside an advisory's affected range. Whether
the vulnerable code is reachable is not assessed (`reachability: not_assessed`).

### SAST

d3argus prefers `opengrep` and falls back to `semgrep`. Both read the same rules and output
format. Only d3argus's own rules are used; nothing is fetched from a rule registry
([ADR-0007](adr/0007-sast-engine-and-rule-licensing.md)).

### Trivy

`trivy config` with embedded checks and no update. Only failed checks become findings.

## History scanning

Running git inside an untrusted repository can execute commands configured in `.git/config`
(`core.fsmonitor`, diff and filter drivers) or hooks. d3argus therefore:

1. never runs git in your working copy; the current commit is read from `.git` files directly;
2. makes a bare `git clone --no-hardlinks` of the repository into the private work area, with
   system and global git configuration disabled and hooks pointed at nothing. A clone does not copy
   the source repository's configuration or hooks;
3. refuses git versions older than 2.45.1, which fixed several local-clone vulnerabilities;
4. deletes the clone at the end of the audit.

A test builds a repository whose configuration and hooks try to create a marker file, then clones
and scans it; the marker must never appear ([tests/security/test_history_clone.py](../tests/security/test_history_clone.py)).

## Rule catalog

Rules live in [`src/d3argus/rules`](../src/d3argus/rules) and are MIT-licensed. Each has positive
and negative test cases in [`tests/rules`](../tests/rules), run with `semgrep --test` in CI.
*High* precision rules produce confirmed findings; *medium* precision rules produce probable ones.

| Rule | Detects | CWE | Precision |
| --- | --- | --- | --- |
| `d3a-python-subprocess-shell-true` | `subprocess` with `shell=True` and a non-constant command | CWE-78 | high |
| `d3a-python-os-system` | `os.system` / `os.popen` with a non-constant command | CWE-78 | high |
| `d3a-python-eval` | `eval` / `exec` of non-constant input | CWE-95 | high |
| `d3a-python-sql-string-building` | SQL built with f-strings, `%`, `+` or `.format` and executed | CWE-89 | medium |
| `d3a-python-yaml-unsafe-load` | YAML loaded with an object-constructing loader | CWE-502 | high |
| `d3a-python-pickle-load` | `pickle.load(s)` | CWE-502 | medium |
| `d3a-python-tls-verification-disabled` | `verify=False`, unverified SSL contexts | CWE-295 | high |
| `d3a-python-jwt-signature-not-verified` | `jwt.decode` without signature verification | CWE-347 | high |
| `d3a-js-eval` | `eval` / `new Function` of non-constant input | CWE-95 | high |
| `d3a-js-child-process-injection` | `child_process.exec(Sync)` with an interpolated command | CWE-78 | high |
| `d3a-js-prisma-raw-unsafe` | Prisma `$queryRawUnsafe` / `$executeRawUnsafe` with a built query | CWE-89 | high |
| `d3a-js-dangerous-html` | `dangerouslySetInnerHTML`, `innerHTML` with unsanitized values | CWE-79 | medium |
| `d3a-js-jwt-none-algorithm` | JWT verification that accepts `none` | CWE-347 | high |
| `d3a-js-tls-verification-disabled` | `NODE_TLS_REJECT_UNAUTHORIZED=0`, `rejectUnauthorized: false` | CWE-295 | high |
| `d3a-gha-script-injection` | Issue, PR or commit text interpolated into a `run:` script | CWE-78 | high |
| `d3a-gha-unpinned-action` | Third-party actions not pinned to a commit SHA | CWE-829 | high (low severity) |
