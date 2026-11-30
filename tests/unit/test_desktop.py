"""The desktop shell's small pure helpers (the window itself is exercised by hand)."""

import os
from pathlib import Path

import pytest

from d3argus.desktop import _tool_path

pytestmark = pytest.mark.skipif(os.name == "nt", reason="the folders are POSIX paths")


def test_finder_path_gains_the_standard_tool_folders(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    (tmp_path / ".local" / "bin").mkdir(parents=True)
    result = _tool_path("/usr/bin:/bin").split(os.pathsep)
    assert result[:2] == ["/usr/bin", "/bin"]  # existing entries keep their priority
    assert str(tmp_path / ".local" / "bin") in result
    assert str(tmp_path / "go" / "bin") not in result  # only folders that exist


def test_tool_path_does_not_duplicate_entries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    local = tmp_path / ".local" / "bin"
    local.mkdir(parents=True)
    assert _tool_path(f"{local}:/bin").split(os.pathsep).count(str(local)) == 1
