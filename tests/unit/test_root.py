from pathlib import Path

import pytest

from d3argus.errors import ScopeError
from d3argus.workspace.root import validate_root
from tests.helpers import symlink, write


def test_existing_directory_is_canonicalized(repo: Path) -> None:
    assert validate_root(repo / ".") == repo.resolve()


def test_missing_directory_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ScopeError, match="does not exist"):
        validate_root(tmp_path / "missing")


def test_file_is_refused(repo: Path) -> None:
    with pytest.raises(ScopeError, match="not a directory"):
        validate_root(write(repo, "file.txt"))


def test_filesystem_root_is_refused() -> None:
    with pytest.raises(ScopeError, match="root of the file system"):
        validate_root(Path(Path.cwd().anchor))


def test_home_directory_is_refused(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    with pytest.raises(ScopeError, match="home directory"):
        validate_root(home, home=home)


def test_ancestor_of_home_is_refused(tmp_path: Path) -> None:
    home = tmp_path / "users" / "alice"
    home.mkdir(parents=True)
    with pytest.raises(ScopeError, match="home directory"):
        validate_root(tmp_path / "users", home=home)


def test_project_inside_home_is_allowed(tmp_path: Path) -> None:
    home = tmp_path / "home"
    project = home / "code" / "app"
    project.mkdir(parents=True)
    assert validate_root(project, home=home) == project.resolve()


@pytest.mark.posix_only
def test_symlinked_root_resolves_to_its_target(tmp_path: Path, repo: Path) -> None:
    link = tmp_path / "link-to-repo"
    symlink(repo, link, directory=True)
    assert validate_root(link) == repo.resolve()
