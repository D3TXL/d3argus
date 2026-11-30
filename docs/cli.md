# Command-line reference

> This page documents what exists today. The full target interface is described in the
> [README](../README.md#planned-interface) and grows with the [roadmap](../ROADMAP.md).

## Commands

### `d3argus scan PATH --dry-run`

Walks the directory, applies scope rules and limits, hashes every included file, and prints what
an audit would cover. **Nothing is copied, stored or sent.**

| Option | Description |
| --- | --- |
| `--dry-run` | Required in this version. Analysis stages arrive in later releases. |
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
| `1` | Audit completed with blocking findings. *(Used once analysis ships.)* |
| `2` | Invalid arguments, configuration or scope, or authorization not confirmed. Nothing was analyzed. |
| `3` | Incomplete: the run finished, but limits were reached or stages were skipped. |
| `4` | Unexpected internal error. |
| `130` | Interrupted by the user. |

## Environment variables

| Variable | Effect |
| --- | --- |
| `D3ARGUS_HOME` | Puts configuration, data and cache under one directory. Useful for CI and tests. |
| `D3ARGUS_DEBUG=1` | Shows full tracebacks for internal errors instead of a one-line summary. Tracebacks may include local paths. |
