import pytest

from d3argus.workspace.globs import Glob, GlobSet


@pytest.mark.parametrize(
    ("pattern", "path", "expected"),
    [
        ("*.min.js", "x.min.js", True),
        ("*.min.js", "a/b/x.min.js", True),
        ("*.min.js", "x.js", False),
        ("src/*.py", "src/a.py", True),
        ("src/*.py", "src/sub/a.py", False),
        ("src/**/*.py", "src/a.py", True),
        ("src/**/*.py", "src/x/y/a.py", True),
        ("docs/**", "docs/a/b.md", True),
        ("docs/**", "src/docs.md", False),
        ("?.txt", "a.txt", True),
        ("?.txt", "ab.txt", False),
        ("a+b(c).txt", "a+b(c).txt", True),
        ("a+b(c).txt", "aab(c).txt", False),
    ],
)
def test_file_matching(pattern: str, path: str, expected: bool) -> None:
    assert Glob.compile(pattern).matches_file(path) is expected


@pytest.mark.parametrize(
    ("pattern", "directory", "expected"),
    [
        ("docs/**", "docs", True),
        ("**/fixtures/**", "tests/fixtures", True),
        ("**/fixtures/**", "fixtures", True),
        ("fixtures", "a/b/fixtures", True),
        ("build/", "pkg/build", True),
        ("docs/**", "documentation", False),
    ],
)
def test_directory_matching(pattern: str, directory: str, expected: bool) -> None:
    assert Glob.compile(pattern).matches_dir(directory) is expected


def test_globset_reports_the_matching_pattern() -> None:
    globs = GlobSet(["*.log", "vendor/**"])
    assert globs.match_file("a/debug.log") == "*.log"
    assert globs.match_dir("vendor") == "vendor/**"
    assert globs.match_file("main.py") is None
    assert not GlobSet([])
