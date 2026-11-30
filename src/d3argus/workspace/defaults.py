"""Built-in scope rules."""

import re

from d3argus.workspace.manifest import ExclusionReason

VCS_DIRECTORIES = frozenset({".git", ".hg", ".svn"})
"""Always excluded. Git history is analyzed separately, from a sanitized clone."""

DEFAULT_EXCLUDED_DIRECTORIES: dict[str, ExclusionReason] = {
    **dict.fromkeys(
        [
            "node_modules",
            "bower_components",
            "jspm_packages",
            ".venv",
            "venv",
            "site-packages",
            ".tox",
            ".nox",
            ".yarn",
            ".pnpm-store",
        ],
        ExclusionReason.DEPENDENCY_DIR,
    ),
    **dict.fromkeys(
        [
            "dist",
            "build",
            ".next",
            ".nuxt",
            ".svelte-kit",
            ".output",
            ".vercel",
            ".eggs",
            "coverage",
            "htmlcov",
        ],
        ExclusionReason.BUILD_OUTPUT,
    ),
    **dict.fromkeys(
        [
            "__pycache__",
            ".mypy_cache",
            ".pytest_cache",
            ".ruff_cache",
            ".hypothesis",
            ".cache",
            ".parcel-cache",
            ".turbo",
        ],
        ExclusionReason.CACHE_DIR,
    ),
}

PROTECTED_FILENAMES = frozenset(
    {
        # JavaScript / TypeScript
        "package.json",
        "package-lock.json",
        "npm-shrinkwrap.json",
        "yarn.lock",
        "pnpm-lock.yaml",
        "bun.lock",
        # Python
        "pyproject.toml",
        "poetry.lock",
        "uv.lock",
        "Pipfile",
        "Pipfile.lock",
        "setup.py",
        "setup.cfg",
        # Containers
        "Dockerfile",
        "docker-compose.yml",
        "docker-compose.yaml",
        "compose.yml",
        "compose.yaml",
    },
)
"""Manifests and lockfiles. Glob exclusions never remove them, so dependency analysis keeps
working when source directories are excluded."""

_PROTECTED_PATTERN = re.compile(r"^(requirements[\w.-]*\.(txt|in)|[\w.-]+\.Dockerfile)$")


def is_protected(filename: str) -> bool:
    return filename in PROTECTED_FILENAMES or _PROTECTED_PATTERN.match(filename) is not None
