"""The walk must never read anything outside the audit root, and must never block or hang."""

import os
import socket
import stat
import sys
from pathlib import Path

import pytest

from d3argus.config.models import ScopeConfig
from d3argus.workspace.fsio import PathBackend, PosixBackend, default_backend
from d3argus.workspace.manifest import ExclusionReason, SnapshotManifest
from d3argus.workspace.walker import _build
from tests.helpers import manifest, paths, reasons, sha256, symlink, write

SECRET = b"OUTSIDE-SECRET-KEY-MATERIAL\n"


def assert_secret_never_hashed(m: SnapshotManifest) -> None:
    assert sha256(SECRET) not in {f.sha256 for f in m.files}


@pytest.mark.posix_only
def test_symlink_to_file_outside_root_is_not_followed(repo: Path, outside: Path) -> None:
    write(repo, "app.py")
    symlink(outside / "id_ed25519", repo / "config" / "deploy_key")
    m = manifest(repo)
    assert paths(m) == ["app.py"]
    exclusion = next(e for e in m.exclusions if e.path == "config/deploy_key")
    assert exclusion.reason is ExclusionReason.SYMLINK
    assert exclusion.detail is not None
    assert "outside the root" in exclusion.detail
    assert_secret_never_hashed(m)


@pytest.mark.posix_only
def test_relative_symlink_escaping_root_is_not_followed(repo: Path, outside: Path) -> None:
    symlink("../outside/id_ed25519", repo / "key")
    m = manifest(repo)
    assert reasons(m)["key"] is ExclusionReason.SYMLINK
    assert_secret_never_hashed(m)


@pytest.mark.posix_only
def test_symlink_to_directory_outside_root_is_not_traversed(repo: Path, outside: Path) -> None:
    symlink(outside, repo / "vendor_link", directory=True)
    m = manifest(repo)
    assert m.files == []
    assert reasons(m)["vendor_link"] is ExclusionReason.SYMLINK
    assert_secret_never_hashed(m)


@pytest.mark.posix_only
def test_symlink_inside_root_does_not_duplicate_its_target(repo: Path) -> None:
    write(repo, "src/real.py")
    symlink("real.py", repo / "src" / "alias.py")
    m = manifest(repo)
    assert paths(m) == ["src/real.py"]
    detail = next(e.detail for e in m.exclusions if e.path == "src/alias.py")
    assert detail is not None
    assert "inside the root" in detail


@pytest.mark.posix_only
def test_symlink_loop_terminates(repo: Path) -> None:
    symlink("b", repo / "a", directory=True)
    symlink("a", repo / "b", directory=True)
    m = manifest(repo)
    assert {e.reason for e in m.exclusions} == {ExclusionReason.SYMLINK}


def test_hardlink_to_file_outside_root_is_skipped(repo: Path, outside: Path) -> None:
    try:
        os.link(outside / "id_ed25519", repo / "innocent.txt")
    except OSError as exc:
        pytest.skip(f"hard links unsupported here: {exc}")
    m = manifest(repo)
    assert reasons(m)["innocent.txt"] is ExclusionReason.HARDLINK
    assert m.coverage_gaps
    assert_secret_never_hashed(m)


def test_hardlinks_can_be_allowed_explicitly(repo: Path, outside: Path) -> None:
    try:
        os.link(outside / "id_ed25519", repo / "linked.txt")
    except OSError as exc:
        pytest.skip(f"hard links unsupported here: {exc}")
    assert paths(manifest(repo, allow_hardlinks=True)) == ["linked.txt"]


@pytest.mark.posix_only
def test_fifo_is_never_opened(repo: Path) -> None:
    os.mkfifo(repo / "pipe")  # opening this for reading would block forever
    write(repo, "ok.py")
    m = manifest(repo)
    assert paths(m) == ["ok.py"]
    assert reasons(m)["pipe"] is ExclusionReason.SPECIAL_FILE


@pytest.mark.posix_only
def test_unix_socket_is_skipped(tmp_path: Path) -> None:
    root = Path(os.path.realpath("/tmp")) / f"d3s-{os.getpid()}"  # short path for AF_UNIX
    root.mkdir()
    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        sock.bind(str(root / "s"))
        assert reasons(manifest(root))["s"] is ExclusionReason.SPECIAL_FILE
    finally:
        sock.close()
        (root / "s").unlink()
        root.rmdir()


@pytest.mark.posix_only
@pytest.mark.skipif(hasattr(os, "geteuid") and os.geteuid() == 0, reason="root ignores modes")
def test_unreadable_file_is_a_coverage_gap(repo: Path) -> None:
    locked = write(repo, "locked.py")
    locked.chmod(0)
    try:
        m = manifest(repo)
    finally:
        locked.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert reasons(m)["locked.py"] is ExclusionReason.UNREADABLE
    assert m.coverage_gaps


class _SwapBackend(PosixBackend):
    """Replaces an entry with a symlink right after it was inspected (a TOCTOU attack)."""

    def __init__(self, root: Path, victim: str, target: Path, *, directory: bool) -> None:
        self.root, self.victim, self.target, self.directory = root, victim, target, directory

    def lstat(self, handle: int, name: str) -> os.stat_result:
        info = super().lstat(handle, name)
        if name == self.victim:
            path = self.root / name
            if self.directory:
                for child in path.iterdir():
                    child.unlink()
                path.rmdir()
            else:
                path.unlink()
            os.symlink(self.target, path)
        return info


@pytest.mark.posix_only
@pytest.mark.skipif(not isinstance(default_backend(), PosixBackend), reason="POSIX backend only")
def test_file_swapped_for_symlink_after_inspection_is_not_read(repo: Path, outside: Path) -> None:
    write(repo, "victim.py")
    backend = _SwapBackend(repo, "victim.py", outside / "id_ed25519", directory=False)
    m = _build(backend, repo, ScopeConfig())
    assert reasons(m)["victim.py"] is ExclusionReason.CHANGED_DURING_SCAN
    assert_secret_never_hashed(m)


@pytest.mark.posix_only
@pytest.mark.skipif(not isinstance(default_backend(), PosixBackend), reason="POSIX backend only")
def test_directory_swapped_for_symlink_is_not_traversed(repo: Path, outside: Path) -> None:
    write(repo, "src/app.py")
    backend = _SwapBackend(repo, "src", outside, directory=True)
    m = _build(backend, repo, ScopeConfig())
    assert reasons(m)["src"] is ExclusionReason.CHANGED_DURING_SCAN
    assert_secret_never_hashed(m)


@pytest.mark.parametrize(
    "name",
    ["-rf", "--help", "$(id).py", "`id`.sh", "a;b.js", "new\nline.py", "\x1b[31mred.py"],
)
def test_hostile_file_names_are_recorded_verbatim(repo: Path, name: str) -> None:
    if sys.platform == "win32" and any(c in name for c in "\n\x1b"):
        pytest.skip("not a valid file name on Windows")
    write(repo, name)
    assert paths(manifest(repo)) == [name]


@pytest.mark.linux_only
def test_undecodable_file_name_is_a_coverage_gap(repo: Path) -> None:
    with open(os.path.join(os.fsencode(repo), b"bad\xffname.py"), "wb") as handle:
        handle.write(b"x = 1\n")
    m = manifest(repo)
    assert m.files == []
    assert m.exclusions[0].reason is ExclusionReason.UNDECODABLE_NAME
    assert "\\udcff" in m.exclusions[0].path


class _PathSwapBackend(PathBackend):
    """Path-based backend (the Windows fallback) under the same swap attack."""

    def __init__(self, root: Path, victim: str, target: Path) -> None:
        self.root, self.victim, self.target = root, victim, target

    def lstat(self, handle: Path, name: str) -> os.stat_result:
        info = super().lstat(handle, name)
        if name == self.victim and not (self.root / name).is_symlink():
            (self.root / name).unlink()
            os.symlink(self.target, self.root / name)
        return info


@pytest.mark.posix_only
def test_path_backend_does_not_follow_links_out_of_the_root(repo: Path, outside: Path) -> None:
    write(repo, "app.py")
    symlink(outside / "id_ed25519", repo / "key")
    symlink(outside, repo / "linked_dir", directory=True)
    m = _build(PathBackend(), repo, ScopeConfig())
    assert paths(m) == ["app.py"]
    assert reasons(m)["key"] is ExclusionReason.SYMLINK
    assert reasons(m)["linked_dir"] is ExclusionReason.SYMLINK
    assert_secret_never_hashed(m)


@pytest.mark.posix_only
def test_path_backend_detects_a_file_swapped_after_inspection(repo: Path, outside: Path) -> None:
    write(repo, "victim.py")
    m = _build(_PathSwapBackend(repo, "victim.py", outside / "id_ed25519"), repo, ScopeConfig())
    assert reasons(m)["victim.py"] is ExclusionReason.CHANGED_DURING_SCAN
    assert_secret_never_hashed(m)
