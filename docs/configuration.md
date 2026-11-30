# Configuration

d3argus reads at most one configuration file, on top of built-in defaults:

1. the file passed with `--config`, or otherwise
2. the user configuration file, if it exists:

| Platform | Location |
| --- | --- |
| macOS | `~/Library/Application Support/d3argus/config.yml` |
| Linux | `$XDG_CONFIG_HOME/d3argus/config.yml` (usually `~/.config/d3argus/config.yml`) |
| Windows | `%LOCALAPPDATA%\d3argus\config.yml` |
| Any, with `D3ARGUS_HOME` set | `$D3ARGUS_HOME/config/config.yml` |

`d3argus init` writes a commented file with the defaults.

## Reference

```yaml
version: 1

scope:
  exclude: []                     # extra glob patterns, relative to the audit root
  use_default_excludes: true      # node_modules, .venv, dist, caches, ...
  max_file_size_bytes: 2097152    # larger files are listed as coverage gaps
  max_files: 100000               # the walk stops here and the run exits with code 3
  max_total_bytes: 1073741824
  max_depth: 64
  allow_hardlinks: false
  trust_repository_config: false

scanners:
  enabled: [gitleaks, osv-scanner, sast, trivy]
  required: [gitleaks, osv-scanner, sast]   # missing or failing => INSUFFICIENT COVERAGE
  timeout_seconds: 600
  scan_history: true                        # secrets in git history, from a sanitized clone
  update_advisories: false                  # allow downloading advisory databases (network)

policy:
  block_threshold: high     # confirmed findings at or above => BLOCKED
  review_threshold: high    # unconfirmed findings at or above => REVIEW REQUIRED
  accepted:                 # reviewed findings the gate stops acting on, until they expire
    - rule: private-key
      path: tests/fixtures/**
      reason: Synthetic keys in test fixtures; none of them is a real credential.
      expires: 2027-06-30

retention:
  keep_snapshots: false     # the snapshot can contain the same secrets as your repository
```

### Accepted risks

An entry in `policy.accepted` tells the release gate to stop acting on findings from one scanner
rule in matching paths. It is for reviewed false positives and decisions you have made, such as a
synthetic key committed to a test. Every entry needs a reason and an expiry date; expired entries
are ignored. Accepted findings stay in the report, marked `accepted_risk` with the reason, scope and
expiry, so nothing disappears silently.

Entries match by rule and path rather than by fingerprint because secret fingerprints use a key that
differs on every installation. Configuration inside an audited repository can never accept a risk
([ADR-0008](adr/0008-repository-configuration-is-untrusted.md)).

### Glob patterns

* `*` matches within one path segment, `?` matches one character, `**` matches across segments.
* A pattern without `/` matches a name at any depth: `*.min.js`, `fixtures`.
* `dir/**` excludes a directory and everything below it.
* Patterns must be relative and may not contain `..`.

**Manifests and lockfiles are never removed by a pattern.** If you exclude `web/**`,
`web/package.json` and `web/pnpm-lock.yaml` are still collected, so dependency analysis keeps
working.

Version control directories (`.git`, `.hg`, `.svn`) are always excluded. Git history is analyzed
separately, from a sanitized clone.

## Format restrictions

Configuration files use a deliberately small subset of YAML. These are rejected with an error:

* explicit tags, including `!!python/...` and `!!str`
* anchors, aliases and merge keys (`&a`, `*a`, `<<`)
* duplicate keys and non-scalar keys
* unknown keys anywhere
* values of the wrong type (`"100"` for a number, `true` for a number)
* files larger than 64 KiB

Error messages name the location of the problem and never repeat the offending value, in case it
was a secret pasted into the wrong field.

## Configuration inside an audited repository

A repository may contain a `.d3argus.yml`. Because the audited code is untrusted input, this file:

* may only contain `version` and `scope.exclude`; anything else causes the whole file to be ignored,
* is **reported but not applied** unless you set `scope.trust_repository_config: true`,
* can never remove manifests or lockfiles, change limits, disable default exclusions, or add
  network destinations.

The reasoning is in [ADR-0008](adr/0008-repository-configuration-is-untrusted.md).
