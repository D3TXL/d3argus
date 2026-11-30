"""Glob patterns for scope exclusions.

Patterns are matched against POSIX paths relative to the audit root:

* ``*`` matches within one path segment, ``?`` matches one character except ``/``.
* ``**`` matches across segments; ``**/`` may match zero directories.
* A pattern without ``/`` matches a name at any depth, like ``.gitignore``.
* A directory is excluded when the pattern matches it, or when the pattern is ``<dir>/**``.
"""

import re
from dataclasses import dataclass


def _translate(pattern: str) -> str:
    out: list[str] = []
    i, n = 0, len(pattern)
    while i < n:
        if pattern.startswith("**/", i):
            out.append("(?:.*/)?")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    return "^" + "".join(out) + "$"


@dataclass(frozen=True)
class Glob:
    pattern: str
    _full: re.Pattern[str]
    _dir: re.Pattern[str] | None

    @classmethod
    def compile(cls, pattern: str) -> "Glob":
        anchored = pattern if "/" in pattern.rstrip("/") else f"**/{pattern}"
        anchored = anchored.rstrip("/") if anchored.endswith("/") else anchored
        full = re.compile(_translate(anchored))
        directory = (
            re.compile(_translate(anchored[: -len("/**")])) if anchored.endswith("/**") else None
        )
        return cls(pattern, full, directory)

    def matches_file(self, relpath: str) -> bool:
        return self._full.match(relpath) is not None

    def matches_dir(self, relpath: str) -> bool:
        if self._full.match(relpath) is not None:
            return True
        return self._dir is not None and self._dir.match(relpath) is not None


class GlobSet:
    def __init__(self, patterns: list[str]) -> None:
        self._globs = [Glob.compile(p) for p in patterns]

    def __bool__(self) -> bool:
        return bool(self._globs)

    def match_file(self, relpath: str) -> str | None:
        return next((g.pattern for g in self._globs if g.matches_file(relpath)), None)

    def match_dir(self, relpath: str) -> str | None:
        return next((g.pattern for g in self._globs if g.matches_dir(relpath)), None)
