"""The file written by ``d3argus init``."""

USER_CONFIG_TEMPLATE = """\
# d3argus configuration
# Reference: https://github.com/D3TXL/d3argus/blob/main/docs/configuration.md
version: 1

scope:
  # Extra glob patterns to leave out, relative to the audit root.
  # Manifests and lockfiles are still collected from excluded directories.
  exclude: []

  # Skip dependency, build, cache and VCS directories (node_modules, .venv, dist, .git, ...).
  use_default_excludes: true

  max_file_size_bytes: 2097152    # 2 MiB
  max_files: 100000
  max_total_bytes: 1073741824     # 1 GiB
  max_depth: 64

  # Files with several hard links can point outside the repository.
  allow_hardlinks: false

  # Apply exclusions from a .d3argus.yml inside the audited repository.
  # The repository is untrusted input: only enable this for code you trust.
  trust_repository_config: false

scanners:
  enabled: [gitleaks, osv-scanner, sast, trivy]
  # A required scanner that is missing or fails makes the verdict INSUFFICIENT COVERAGE.
  required: [gitleaks, osv-scanner, sast]
  timeout_seconds: 600
  # Scan git history for secrets, from a sanitized clone of the repository.
  scan_history: true
  # Allow downloading advisory databases during audits (network). Otherwise use --update-advisories.
  update_advisories: false

policy:
  # Confirmed findings at or above this severity make the verdict BLOCKED.
  block_threshold: high
  # Unconfirmed findings at or above this severity make the verdict REVIEW REQUIRED.
  review_threshold: high

retention:
  # Keep the copy of audited files after each audit. It can contain the same secrets as your code.
  keep_snapshots: false
"""
