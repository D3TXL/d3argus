import posixpath

import pytest
from hypothesis import given
from hypothesis import strategies as st

from d3argus.relpath import MAX_RELPATH_LENGTH, validate_relpath


@pytest.mark.parametrize(
    "value",
    ["a", "a/b.txt", "dir/.hidden", "with space/file", "app/api/[id]/route.ts", "a\\b"],
)
def test_accepts_relative_paths(value: str) -> None:
    assert validate_relpath(value) == value


@pytest.mark.parametrize(
    "value",
    [
        "",
        "/etc/passwd",
        "\\\\server\\share",
        "\\windows",
        "C:/Windows",
        "c:relative",
        "../secret",
        "a/../../b",
        "./a",
        "a//b",
        "a/",
        "a/\x00b",
        "x" * (MAX_RELPATH_LENGTH + 1),
    ],
)
def test_rejects_unsafe_paths(value: str) -> None:
    with pytest.raises(ValueError):
        validate_relpath(value)


@given(st.text(min_size=1, max_size=200))
def test_accepted_paths_never_escape_the_root(value: str) -> None:
    try:
        validate_relpath(value)
    except ValueError:
        return
    joined = posixpath.normpath(posixpath.join("/audit/root", value))
    assert joined.startswith("/audit/root/")
