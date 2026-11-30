from pathlib import Path

from d3argus.workspace.manifest import ExclusionReason
from tests.helpers import manifest, paths, reasons, sha256, write


def test_files_are_listed_sorted_with_content_hashes(repo: Path) -> None:
    write(repo, "b.py", "b = 2\n")
    write(repo, "a/z.ts", "export {}\n")
    write(repo, "a/a.ts", "export {}\n")
    m = manifest(repo)
    assert paths(m) == ["a/a.ts", "a/z.ts", "b.py"]
    assert m.files[2].sha256 == sha256(b"b = 2\n")
    assert m.files[2].size == 6
    assert not m.truncated


def test_default_excludes(repo: Path) -> None:
    for directory in ["node_modules/x", ".venv/lib", "dist", "__pycache__", ".next/cache"]:
        write(repo, f"{directory}/file.js")
    write(repo, ".git/HEAD", "ref: refs/heads/main\n")
    write(repo, "src/index.ts")
    m = manifest(repo)
    assert paths(m) == ["src/index.ts"]
    r = reasons(m)
    assert r["node_modules"] is ExclusionReason.DEPENDENCY_DIR
    assert r[".venv"] is ExclusionReason.DEPENDENCY_DIR
    assert r["dist"] is ExclusionReason.BUILD_OUTPUT
    assert r["__pycache__"] is ExclusionReason.CACHE_DIR
    assert r[".git"] is ExclusionReason.VCS_METADATA


def test_default_excludes_can_be_disabled_but_vcs_metadata_cannot(repo: Path) -> None:
    write(repo, "node_modules/pkg/index.js")
    write(repo, ".git/config", "[core]\n")
    m = manifest(repo, use_default_excludes=False)
    assert paths(m) == ["node_modules/pkg/index.js"]
    assert reasons(m)[".git"] is ExclusionReason.VCS_METADATA


def test_user_excluded_directory_keeps_manifests_and_lockfiles(repo: Path) -> None:
    write(repo, "web/package.json", "{}")
    write(repo, "web/pnpm-lock.yaml", "")
    write(repo, "web/src/app.ts")
    write(repo, "web/api/requirements-dev.txt", "pytest\n")
    m = manifest(repo, exclude=["web/**"])
    assert paths(m) == ["web/api/requirements-dev.txt", "web/package.json", "web/pnpm-lock.yaml"]
    assert all(f.manifest for f in m.files)
    assert reasons(m)["web"] is ExclusionReason.USER_EXCLUDE


def test_user_file_patterns_never_remove_lockfiles(repo: Path) -> None:
    write(repo, "uv.lock", "")
    write(repo, "notes.lock", "")
    m = manifest(repo, exclude=["*.lock"])
    assert paths(m) == ["uv.lock"]
    assert reasons(m)["notes.lock"] is ExclusionReason.USER_EXCLUDE


def test_nested_repositories_are_not_followed(repo: Path) -> None:
    write(repo, "vendor/lib/.git/HEAD", "ref: refs/heads/main\n")
    write(repo, "vendor/lib/code.py")
    write(repo, "app.py")
    m = manifest(repo)
    assert paths(m) == ["app.py"]
    assert reasons(m)["vendor/lib"] is ExclusionReason.NESTED_REPOSITORY


def test_binary_files_are_excluded(repo: Path) -> None:
    write(repo, "logo.png", b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR")
    m = manifest(repo)
    assert m.files == []
    assert reasons(m)["logo.png"] is ExclusionReason.BINARY


def test_large_files_are_a_coverage_gap(repo: Path) -> None:
    write(repo, "bundle.js", "x" * 2048)
    m = manifest(repo, max_file_size_bytes=1024)
    assert reasons(m)["bundle.js"] is ExclusionReason.TOO_LARGE
    assert [g.path for g in m.coverage_gaps] == ["bundle.js"]
    assert not m.truncated


def test_file_limit_stops_the_walk(repo: Path) -> None:
    for i in range(5):
        write(repo, f"f{i}.py")
    m = manifest(repo, max_files=3)
    assert len(m.files) == 3
    assert m.truncated
    assert ExclusionReason.FILE_LIMIT in set(reasons(m).values())


def test_total_size_limit_stops_the_walk(repo: Path) -> None:
    for i in range(4):
        write(repo, f"f{i}.py", "x" * 100)
    m = manifest(repo, max_total_bytes=250)
    assert len(m.files) == 2
    assert m.truncated


def test_depth_limit(repo: Path) -> None:
    write(repo, "a/b/c/d/deep.py")
    m = manifest(repo, max_depth=2)
    assert m.files == []
    assert reasons(m)["a/b/c"] is ExclusionReason.TOO_DEEP


def test_content_hash_is_deterministic_and_content_sensitive(repo: Path) -> None:
    target = write(repo, "app.py", "a = 1\n")
    first, second = manifest(repo), manifest(repo)
    assert first.content_sha256 == second.content_sha256
    target.write_text("a = 2\n")
    assert manifest(repo).content_sha256 != first.content_sha256


def test_git_revision_is_recorded(repo: Path) -> None:
    commit = "f" * 40
    write(repo, ".git/HEAD", "ref: refs/heads/main\n")
    write(repo, ".git/refs/heads/main", commit + "\n")
    assert manifest(repo).revision.commit == commit
