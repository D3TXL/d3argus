import os
import sys
from pathlib import Path

import pytest

# Sample applications parsed by the context engine; their own tests are not ours to run.
collect_ignore_glob = ["fixtures/apps/*"]

from tests.dashboard import memory_keyring  # noqa: E402, F401  (fixture shared by dashboard tests)


@pytest.fixture(autouse=True)
def isolated_home(
    tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """Every test gets its own D3ARGUS_HOME so user configuration never leaks in."""
    home = tmp_path_factory.mktemp("d3argus-home")
    monkeypatch.setenv("D3ARGUS_HOME", str(home))
    monkeypatch.delenv("D3ARGUS_DEBUG", raising=False)
    return home


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "repo"
    root.mkdir()
    return root


@pytest.fixture
def outside(tmp_path: Path) -> Path:
    """A directory next to the audited repository, standing in for ~/.ssh and friends."""
    secret_dir = tmp_path / "outside"
    secret_dir.mkdir()
    (secret_dir / "id_ed25519").write_text("OUTSIDE-SECRET-KEY-MATERIAL\n")
    return secret_dir


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    for item in items:
        if "posix_only" in item.keywords and os.name != "posix":
            item.add_marker(pytest.mark.skip(reason="POSIX file system semantics required"))
        if "linux_only" in item.keywords and not sys.platform.startswith("linux"):
            item.add_marker(pytest.mark.skip(reason="Linux file system semantics required"))
