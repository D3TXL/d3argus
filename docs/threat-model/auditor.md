# Threat model: the auditor itself

> **Status: initial, Phase 0.** Updated at the end of every phase. Each mitigation becomes a test before the phase that implements it can close.

A security tool that reads hostile code is itself an attack surface. This document covers d3argus v1 running on a developer machine or CI runner while it audits a repository that may have been written by an attacker.

## Assets

| ID | Asset | Why it matters |
| --- | --- | --- |
| A1 | Host secrets outside the repository: SSH keys, cloud credentials, other projects | Reading them is the most direct way to turn a code review into a compromise |
| A2 | Provider API keys | Direct financial and account abuse |
| A3 | Audited source code, including secrets in it | Confidentiality of the user's work |
| A4 | Audit results | An unpublished list of vulnerabilities is sensitive |
| A5 | Integrity of the verdict | A false CONDITIONAL PASS is a security failure, not a cosmetic one |
| A6 | Provider spend | Runaway costs are a denial of service against the user's wallet |
| A7 | Host integrity | Arbitrary code execution on the user's machine |

## Adversaries

| ID | Adversary | Capability |
| --- | --- | --- |
| ADV1 | **Author of the audited repository** (primary) | Full control of file contents, file names, symlinks, sizes, git metadata and anything a model will read |
| ADV2 | A web page open in the user's browser | Can send requests to `localhost`, attempt DNS rebinding |
| ADV3 | Model output | Wrong, manipulated through ADV1's injected text, or simply malformed |
| ADV4 | Compromised scanner release or download path | Supplies the binary d3argus executes |
| ADV5 | Other local users or processes on a shared machine | Can read world-readable files |
| ADV6 | Malicious contribution to d3argus or a compromised CI dependency | Targets everyone who installs the tool |

Out of scope: an already compromised host or OS, a provider that misuses data it was legitimately sent (that is a trust decision documented in [privacy](../architecture/privacy.md)), side channels and physical access.

## Trust boundaries

```mermaid
flowchart LR
    subgraph untrusted[Untrusted input]
        REPO[(Audited repository)]
        LLMOUT[Model responses]
        WEB[Browser pages]
    end
    subgraph host[User account on the host]
        subgraph d3[d3argus process]
            WS[Workspace and snapshot]
            ENG[Engine and policy]
            EG[Egress guard]
            API[Local API]
        end
        SCN[Scanner subprocesses]
        STORE[(Local state)]
        HOME[(Home dir secrets)]
    end
    subgraph remote[Remote]
        PROV[LLM providers]
    end

    REPO -- TB1 --> WS
    ENG -- TB2 --> SCN
    EG -- TB3 --> PROV
    PROV -- TB4 --> LLMOUT --> ENG
    WEB -- TB5 --> API
    ENG -- TB6 --> STORE
    ENG -. must never read .-> HOME
```

| Boundary | Description |
| --- | --- |
| TB1 | Repository content enters d3argus |
| TB2 | d3argus hands untrusted files to third-party parsers (scanners) |
| TB3 | Data leaves the machine |
| TB4 | Model output comes back in |
| TB5 | Browser talks to the local API |
| TB6 | d3argus writes state other local principals might read |
| TB7 | Reports and remediation tasks leave d3argus: SARIF to code hosts, HTML to colleagues, Markdown to coding agents |

## Threats

STRIDE category in brackets.

| ID | Boundary | Threat | Mitigation | Residual risk |
| --- | --- | --- | --- | --- |
| T-01 | TB1, TB4 | Prompt injection in repository content makes a model invent, downplay or suppress findings [T] | Roles have no tools; schema-validated output; evidence validated in code; independent cross-provider review; scanners are unaffected; injection-like text is reported as a finding | **Suppression remains possible.** Reduced, not eliminated. |
| T-02 | TB1 | A symlink in the repository points outside the root (e.g. to `~/.ssh/id_ed25519`), its content is read and sent to a provider [I] | `lstat` every entry; symlinks are recorded but never followed out of the root; resolved paths must stay under the canonical root; the snapshot contains regular files only | Windows junctions and reparse points need dedicated tests |
| T-03 | TB1 | A hard link to a file outside the root, e.g. produced when extracting an untrusted archive [I] | Files with more than one link are skipped and reported unless the user opts in | Platform-dependent link counts |
| T-04 | TB1, TB2 | Path traversal through file names or scanner output (`../../`), later used as a path [T, I] | Every path from any source is re-validated against the snapshot index before use | |
| T-05 | TB1, TB2 | Repository-local git configuration or attributes run commands when a git-based tool runs: `core.fsmonitor`, diff `textconv`, filter drivers, hooks [E] | Never run git in the user's working copy. History scans run on a fresh clone in a private temp directory: hooks are not copied, repository config is not inherited, system and global config are disabled, and our own git calls pass `--no-textconv --no-ext-diff`. Each third-party tool that shells out to git is verified against a booby-trapped fixture in Phase 2. Submodules are never fetched. `doctor` refuses git versions with known clone vulnerabilities. | Relies on git's own guarantees for local clones |
| T-06 | TB2 | A crafted file exploits a scanner's parser [E] | Scanners run with a minimal environment (no API keys, no real `HOME`), timeouts, output size caps, and resource limits where the OS supports them. Optional container mode: read-only mount, no network. | **Without container mode, a scanner exploit runs as the user.** Container mode is recommended for code you do not trust. |
| T-07 | TB2 | Command or argument injection through tool invocation [E] | Argument vectors only, never a shell. Argument templates are fixed in code. Only validated snapshot paths are interpolated, and they are passed after `--` where the tool supports it. Tests use names with leading dashes, newlines and `$(…)`. | |
| T-08 | TB1 | Resource exhaustion: huge files, millions of files, deep nesting, pathological regex inputs [D] | Size and count limits at snapshot time, parser timeouts, no archive extraction in v1. Hit limits are reported as coverage gaps. | |
| T-09 | TB3 | Secrets in the audited code are sent to a provider [I] | Redaction inside the egress guard, transfer preview, transfer ledger, tests against a synthetic secret corpus | Unknown secret formats |
| T-10 | TB3 | Code is sent to an unauthorized destination through failover, misconfiguration or an injected base URL [I] | Destinations come only from user config. In-repo config cannot add destinations. No silent failover. TLS verification cannot be disabled from config. | |
| T-11 | TB4, TB7 | Model or repository text rendered as markup in the dashboard or an HTML report (stored XSS) [T, E] | All such text is untrusted. Markdown rendered through a sanitizer with no raw HTML and a link-scheme allowlist. Strict CSP without `unsafe-inline`. HTML reports contain no scripts, or only hash-pinned ones. | |
| T-12 | TB1, TB4 | Terminal escape sequences in file names, code or model output printed by the CLI [T] | Control characters and ANSI sequences are escaped before printing; Rich markup is disabled for untrusted strings | |
| T-13 | TB5 | CSRF or DNS rebinding against the local API [S, E] | Bind to `127.0.0.1`. Random per-launch token passed in the URL fragment and sent as a header. `Host` allowlist, `Origin` check, no CORS, no state-changing `GET`. The event stream requires the token too. | |
| T-14 | TB5 | Dashboard exposed to the local network by mistake [I] | The dashboard binds to 127.0.0.1 only; there is no option to listen elsewhere | |
| T-15 | TB6 | Keys or results readable by other local users [I] | Keys in the OS keychain. Data directory `0700`, files `0600`. No plaintext secrets on disk. | Windows ACL behavior to be tested |
| T-16 | ADV4 | Tampered scanner binary [E] | No automatic downloads. The install command pins versions and SHA-256 digests and verifies vendor signatures or provenance where published. Every report lists each tool's path and version. | Tools installed by the user from other sources are trusted as-is, and reported |
| T-17 | TB1 | The audited repository hides code or relaxes auditor policy through an in-repo config file, e.g. "exclude `backdoor/**`" [T] | In-repo config is reported but **not applied** unless the user opts in ([ADR-0008](../adr/0008-repository-configuration-is-untrusted.md)). It accepts only exclusions, can never remove manifests or lockfiles, change limits or add destinations, and any invalid content makes d3argus ignore the whole file. | Users who opt in trust the repository |
| T-18 | A5 | A crashed or timed-out scanner is read as "clean" [T, R] | Every tool run has an explicit status. A failed required tool is a coverage gap, and coverage gaps drive INSUFFICIENT COVERAGE. | |
| T-19 | A6 | Cost runaway through a large repository or retry loops [D] | Budget reservations before every request, bounded retries, fixed pipeline without agent loops | |
| T-20 | ADV6 | Malicious pull request or compromised CI dependency [E] | Least-privilege workflow tokens, no secrets on `pull_request` runs, third-party actions pinned by commit SHA, dependency review, mandatory review of security-sensitive paths | |
| T-21 | TB5 | Script in the desktop window calls native code through the pywebview bridge, or the window is navigated to another site that then uses the bridge [E] | The bridge exposes one function, a folder picker that returns only the folder the user chose in a native dialog. The page is the local app under the same CSP; links to other sites open in the system browser, not in the window. | The bridge is reachable by any script that runs in the window, which is why it stays this small |
| T-22 | TB5, ADV4 | d3argus runs LM Studio's `lms` tool, or LM Studio's server is exposed beyond this machine [E, I] | `lms` is located on the PATH or in LM Studio's own install folder, never from configuration or a repository; it runs with fixed arguments, no shell, a minimal environment and an empty working directory. The server is started with `--bind 127.0.0.1` and never with `--cors`. Its address is accepted from the environment only if it is a loopback address. | A tampered `lms` binary runs as the user, like any tool the user installed |
| T-21 | TB7 | Exported remediation tasks act as an injection vector for the coding agent that consumes them [T] | Tasks are framed as data derived from untrusted code, contain acceptance criteria rather than commands, and include no executable instructions | Depends on the consuming agent |
| T-22 | TB7 | Shared reports leak vulnerability details or code [I] | Secrets always masked; option to omit code excerpts; reports marked confidential by default | |

## Implementation status

Mitigations that exist in code today, with the tests that hold them in place. Everything else in
the table above is design, not yet implemented.

| Threat | Implemented in | Tests |
| --- | --- | --- |
| T-02 symlink escape | `workspace/fsio.py`, `workspace/walker.py` | `tests/security/test_walker_isolation.py` |
| T-02 swap between inspection and open | descriptor-relative opens with `O_NOFOLLOW` and identity checks | `test_file_swapped_for_symlink_after_inspection_is_not_read`, `test_directory_swapped_for_symlink_is_not_traversed`, path-backend variants |
| T-03 hard links | `walker.py` (checked on `lstat` and on the open descriptor) | `test_hardlink_to_file_outside_root_is_skipped` |
| T-04 path traversal | `relpath.py`, schema path types | `tests/unit/test_relpath.py` (property-based) |
| T-05 git configuration | revision read from `.git` files; history scanned from a sanitized bare clone with system/global config disabled; git < 2.45.1 refused | `tests/unit/test_gitmeta.py`, `tests/security/test_history_clone.py` (booby-trapped repository) |
| T-06 scanner exploitation (partial) | `scanners/runner.py`: minimal environment, private `HOME`, timeouts, output caps, POSIX resource limits. Container mode not implemented yet. | `tests/unit/test_runner.py` |
| T-07 argument injection | argument vectors only; snapshot paths passed as single arguments | `test_arguments_are_never_interpreted_by_a_shell` |
| T-09 secrets at rest | gitleaks report read from stdout; secrets masked in all stored text and fingerprinted with a keyed HMAC | `test_real_secret_is_detected_and_never_stored_in_plaintext` (scans every file in the data directory) |
| T-18 silent coverage loss | every tool run has a status; failed or missing required scanners force INSUFFICIENT COVERAGE | `tests/integration/test_audit.py` |
| T-08 resource exhaustion | file, size, depth and recording limits; FIFOs never opened | `tests/unit/test_walker_scope.py`, `test_fifo_is_never_opened` |
| T-08 hostile code in the context engine | `context/`: code is parsed, never imported or executed; 1 MB per file, 20,000 files and 5,000 routes; names clipped to 300 characters; parse failures recorded; an engine crash marks the `context` run as failed and the audit continues | `tests/security/test_context_hostile.py`, `test_context_engine_failure_does_not_stop_the_audit` |
| T-12 terminal escapes | `text.py`, Rich markup disabled | `tests/unit/test_text.py` (property-based), `test_untrusted_names_cannot_inject_terminal_sequences` |
| T-15 local permissions | `appdirs.py`, `cli/app.py` (`0700` directories, `0600` files) | `test_init_creates_private_configuration` |
| T-10 egress destinations | `providers/egress.py`: fixed host per provider checked on every request, HTTPS only (loopback for Ollama), no redirects, environment proxies ignored, base URLs not configurable | `test_egress_only_reaches_the_providers_own_host`, `test_only_providers_may_open_network_connections` |
| T-11 stored XSS in the dashboard | strict CSP without `unsafe-inline`; model and repository text rendered as text, Markdown without raw HTML, links or images | `test_every_response_carries_a_strict_policy`, `test_untrusted_text_is_never_markup` (real browser) |
| T-13 CSRF and DNS rebinding | `api/security.py`: Host allowlist, Origin and `Sec-Fetch-Site` checks, per-launch token in a header, no CORS | `tests/security/test_dashboard_boundary.py` |
| T-14 network exposure | `api/server.py` binds 127.0.0.1 only | by construction |
| Secrets in chat egress | `redaction/patterns.py` and known values, applied in `providers/egress.py`; cloud chats need the accepted preview's hash | `test_synthetic_secrets_are_masked_before_egress`, `test_cloud_chat_requires_the_previewed_context` |
| T-17 repository configuration | `config/yamlsafe.py`, `walker.py` | `tests/security/test_repository_config.py`, `tests/security/test_config_attacks.py` |
| T-20 project supply chain | `.github/workflows/ci.yml`: read-only token, no secrets, actions pinned by SHA, checksum-verified gitleaks, pip-audit | CI |

On Windows, the path-based fallback cannot open intermediate directories relative to a verified
handle, so a narrow race remains between checking a directory and listing it. File contents are
still verified against the inspected entry after opening.

## Open questions

- Which Windows mechanisms can enforce scanner isolation without administrator rights.
- How Linux secret storage behaves on headless CI runners without a Secret Service daemon, and whether the environment-variable fallback should require an explicit opt-in.
- Whether each candidate scanner disables git `textconv` and external diff drivers when it shells out to git (to be tested in Phase 2, see T-05).
