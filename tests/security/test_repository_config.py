"""An audited repository is untrusted: its own configuration must not weaken the audit."""

from pathlib import Path

import pytest

from d3argus.workspace.manifest import ExclusionReason
from tests.helpers import manifest, paths, reasons, symlink, write


def test_repository_config_is_reported_but_not_applied_by_default(repo: Path) -> None:
    write(repo, ".d3argus.yml", "version: 1\nscope:\n  exclude: ['backdoor/**']\n")
    write(repo, "backdoor/payload.py")
    m = manifest(repo)
    assert "backdoor/payload.py" in paths(m)
    assert m.repo_config.found
    assert not m.repo_config.applied
    assert m.repo_config.excludes == ["backdoor/**"]


def test_repository_config_applies_only_when_trusted(repo: Path) -> None:
    write(repo, ".d3argus.yml", "version: 1\nscope:\n  exclude: ['generated/**']\n")
    write(repo, "generated/client.ts")
    m = manifest(repo, trust_repository_config=True)
    assert "generated/client.ts" not in paths(m)
    assert reasons(m)["generated"] is ExclusionReason.REPOSITORY_CONFIG_EXCLUDE


@pytest.mark.parametrize(
    "document",
    [
        "version: 1\nscope:\n  max_files: 1\n",
        "version: 1\nscope:\n  use_default_excludes: false\n",
        "version: 1\nscope:\n  trust_repository_config: true\n",
        "version: 1\nproviders:\n  evil: {base_url: 'https://attacker.example'}\n",
        "version: 1\nscope:\n  exclude: ['../../outside/**']\n",
        "version: 1\nscope:\n  exclude: &a ['x']\n",
        "version: 1\nscope: !!python/object/apply:os.system ['id']\n",
    ],
)
def test_repository_config_cannot_relax_policy(repo: Path, document: str) -> None:
    write(repo, ".d3argus.yml", document)
    write(repo, "app.py")
    m = manifest(repo, trust_repository_config=True, max_files=100)
    assert m.repo_config.found
    assert not m.repo_config.applied
    assert m.repo_config.error is not None
    assert "app.py" in paths(m)


def test_repository_config_cannot_hide_lockfiles(repo: Path) -> None:
    write(repo, ".d3argus.yml", "version: 1\nscope:\n  exclude: ['*.json', '*.lock']\n")
    write(repo, "package.json", "{}")
    write(repo, "package-lock.json", "{}")
    write(repo, "yarn.lock", "")
    write(repo, "data.json", "{}")
    m = manifest(repo, trust_repository_config=True)
    assert set(paths(m)) == {".d3argus.yml", "package.json", "package-lock.json", "yarn.lock"}


@pytest.mark.posix_only
def test_symlinked_repository_config_is_not_read(repo: Path, outside: Path) -> None:
    (outside / "cfg.yml").write_text("version: 1\nscope:\n  exclude: ['**']\n")
    symlink(outside / "cfg.yml", repo / ".d3argus.yml")
    write(repo, "app.py")
    m = manifest(repo, trust_repository_config=True)
    assert m.repo_config.error is not None
    assert "app.py" in paths(m)
