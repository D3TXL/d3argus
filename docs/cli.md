# Command-line reference

> This page documents what exists today. The full target interface is described in the
> [README](../README.md#planned-interface) and grows with the [roadmap](../ROADMAP.md).

## Commands

### `d3argus scan PATH`

Runs a deterministic audit: snapshot, inventory, application context, scanners, evidence
validation, release gate, report. Requires the same authorization confirmation as a dry run.

| Option | Description |
| --- | --- |
| `--authorized` | Confirms you are allowed to audit this code. |
| `--update-advisories` | Download the latest OSV advisory databases first. The only network access d3argus makes, and only when asked. |
| `--history` / `--no-history` | Scan git history for secrets from a sanitized clone (default: on). |
| `--format text\|json` | Summary table (default) or the full `report/v1` JSON on stdout. |
| `--report-out FILE` | Also write the JSON report. Refused inside the audited directory. |
| `--config FILE` | Use this configuration file. |

The exit code follows the verdict: `1` for BLOCKED, `3` for INSUFFICIENT COVERAGE, `0` for REVIEW
REQUIRED and CONDITIONAL PASS.

### `d3argus routes PATH`

Prints the application's routes with their guards, data access and handler location, as recovered
by the [context engine](architecture/context.md). No scanner runs and nothing is executed: the
files are copied to a private snapshot, parsed, and the snapshot is deleted.

| Option | Description |
| --- | --- |
| `--authorized` | Confirms you are allowed to audit this code. |
| `--unguarded` | Only list routes where no guard was found. |
| `--format text\|json` | Table (default) or the full `context/v1` document on stdout. |
| `--config FILE` | Use this configuration file (its scope rules apply). |

### `d3argus app`

Opens d3argus as a desktop application, in its own window, on the same local server as
`d3argus dashboard`. Needs the `desktop` extra. See the [app guide](dashboard.md).

| Option | Description |
| --- | --- |
| `--page` | Page to open first (`command`, `overview`, `audits`, `findings`, `surface`, `chat`, `models`, `activity`, `settings`). |

### `d3argus dashboard`

Opens the local dashboard: audits, findings, attack surface, chat about an audit, and model
management. It listens on 127.0.0.1 only and prints an address that contains this session's access
token. See the [dashboard guide](dashboard.md).

| Option | Description |
| --- | --- |
| `--port`, `-p` | Port on 127.0.0.1 (default: any free port). |
| `--no-browser` | Print the address instead of opening it. |

### `d3argus status`, `findings ID`, `report ID`, `purge ID|--all`

`status` lists recent audits. `findings` prints an audit's findings (`--format json`, `--all` to
include rejected ones). `report` exports the full JSON report. `purge` deletes stored audits.
Audit ids can be shortened to any unique prefix of at least six characters.

### `d3argus scan PATH --dry-run`

Walks the directory, applies scope rules and limits, hashes every included file, and prints what
an audit would cover. **Nothing is copied, stored or sent.**

| Option | Description |
| --- | --- |
| `--dry-run` | Only build the manifest. |
| `--authorized` | Confirms you are allowed to audit this code. Without it, d3argus asks interactively, and refuses in non-interactive runs. |
| `--config FILE`, `-c` | Use this configuration file instead of the user default. |
| `--format text\|json`, `-f` | Human-readable summary (default) or the full manifest as JSON on stdout. |
| `--manifest-out FILE` | Also write the manifest as JSON. Refused if the file would be inside the audited directory, which d3argus treats as read-only. |

The audit root must be an existing directory. The file system root, your home directory and any
directory that contains your home directory are refused.

### `d3argus doctor`

Reports the Python version, platform, file-isolation mode, configuration source, data directory
permissions, and which external tools are installed. Tool versions are read from a neutral
temporary directory with a minimal environment, never from inside a repository.

### `d3argus init [--force]`

Creates the user configuration file (mode `0600`) and the data directory (mode `0700`) on POSIX
systems. An existing configuration is never overwritten without `--force`.

### `d3argus version`, `d3argus --version`

Prints the installed version.

## Exit codes

Stable, so CI pipelines can depend on them.

| Code | Meaning |
| :---: | --- |
| `0` | Success. For audits: completed with nothing at or above the blocking threshold. |
| `1` | Audit completed with blocking findings (verdict BLOCKED). |
| `2` | Invalid arguments, configuration or scope, or authorization not confirmed. Nothing was analyzed. |
| `3` | Incomplete: limits were reached, or a required scanner was missing or failed (verdict INSUFFICIENT COVERAGE). |
| `4` | Unexpected internal error. |
| `130` | Interrupted by the user. |

## Environment variables

| Variable | Effect |
| --- | --- |
| `D3ARGUS_HOME` | Puts configuration, data and cache under one directory. Useful for CI and tests. |
| `D3ARGUS_LMSTUDIO_URL` | LM Studio's address when it is not `http://127.0.0.1:1234`. Loopback addresses only; anything else is ignored. |
| `OLLAMA_HOST` | Ollama's address, read the same way as Ollama itself. Loopback addresses only. |
| `D3ARGUS_DEBUG=1` | Shows full tracebacks for internal errors instead of a one-line summary. Tracebacks may include local paths. |
