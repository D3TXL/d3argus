from pathlib import Path

import pytest

from d3argus.workspace.fsio import Backend, PosixBackend, default_backend
from d3argus.workspace.gitmeta import read_revision
from d3argus.workspace.manifest import Revision
from tests.helpers import symlink, write

COMMIT = "0123456789abcdef0123456789abcdef01234567"


def _read[H](backend: Backend[H], root: Path) -> Revision:
    handle = backend.open_root(root)
    try:
        return read_revision(backend, handle)
    finally:
        backend.close_dir(handle)


def revision(root: Path) -> Revision:
    backend = default_backend()
    if isinstance(backend, PosixBackend):
        return _read(backend, root)
    return _read(backend, root)


def test_no_git_directory(repo: Path) -> None:
    assert revision(repo).vcs == "none"


def test_branch_with_loose_ref(repo: Path) -> None:
    write(repo, ".git/HEAD", "ref: refs/heads/main\n")
    write(repo, ".git/refs/heads/main", f"{COMMIT}\n")
    rev = revision(repo)
    assert (rev.vcs, rev.ref, rev.commit) == ("git", "refs/heads/main", COMMIT)
    assert rev.dirty is None


def test_branch_from_packed_refs(repo: Path) -> None:
    write(repo, ".git/HEAD", "ref: refs/heads/feature/x\n")
    write(repo, ".git/packed-refs", f"# pack-refs with: peeled\n{COMMIT} refs/heads/feature/x\n")
    assert revision(repo).commit == COMMIT


def test_detached_head(repo: Path) -> None:
    write(repo, ".git/HEAD", f"{COMMIT}\n")
    rev = revision(repo)
    assert rev.commit == COMMIT
    assert rev.ref is None


def test_unborn_branch(repo: Path) -> None:
    write(repo, ".git/HEAD", "ref: refs/heads/main\n")
    rev = revision(repo)
    assert rev.commit is None
    assert rev.note == "branch has no commits yet"


@pytest.mark.parametrize(
    "head",
    ["ref: ../../../etc/passwd", "ref: refs/heads/../../config", "ref: refs/heads/x.lock", "junk"],
)
def test_suspicious_head_is_not_followed(repo: Path, head: str) -> None:
    write(repo, ".git/HEAD", head)
    rev = revision(repo)
    assert rev.commit is None


def test_git_file_from_worktree_is_not_followed(repo: Path) -> None:
    write(repo, ".git", "gitdir: /somewhere/else/.git/worktrees/x\n")
    rev = revision(repo)
    assert rev.commit is None
    assert rev.note is not None
    assert "not followed" in rev.note


@pytest.mark.posix_only
def test_ref_symlinked_outside_the_repository_is_not_read(repo: Path, outside: Path) -> None:
    (outside / "fake-ref").write_text(f"{COMMIT}\n")
    write(repo, ".git/HEAD", "ref: refs/heads/main\n")
    symlink(outside / "fake-ref", repo / ".git" / "refs" / "heads" / "main")
    assert revision(repo).commit is None
