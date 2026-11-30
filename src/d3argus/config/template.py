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
"""
