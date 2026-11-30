"""Read the checked-out revision without running git.

Running git inside an untrusted repository can execute commands configured in ``.git/config``
(``core.fsmonitor``, diff and filter drivers). d3argus therefore never runs git in the audited
working copy. The current commit is read directly from ``.git/HEAD`` and the refs, with the same
link-refusing reads as any other file.
"""

import re
import stat

from d3argus.workspace.fsio import Backend, is_link, read_small_file
from d3argus.workspace.manifest import Revision

_OBJECT_ID = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
_REF_NAME = re.compile(r"^refs/[A-Za-z0-9._/-]{1,240}$")
_MAX_HEAD = 4096
_MAX_PACKED_REFS = 8 * 1024 * 1024

_DIRTY_NOTE = "working tree state not determined: d3argus never runs git in your working copy"


def _valid_ref(ref: str) -> bool:
    return (
        _REF_NAME.match(ref) is not None
        and ".." not in ref
        and "//" not in ref
        and not ref.endswith(("/", ".lock"))
    )


def read_revision[H](backend: Backend[H], root: H) -> Revision:
    try:
        info = backend.lstat(root, ".git")
    except OSError:
        return Revision(vcs="none")
    if is_link(info):
        return Revision(vcs="git", note=".git is a symbolic link and was not followed")
    if stat.S_ISREG(info.st_mode):
        return Revision(vcs="git", note=".git is a file (worktree or submodule); not followed")
    if not stat.S_ISDIR(info.st_mode):
        return Revision(vcs="none")

    head = read_small_file(backend, root, [".git", "HEAD"], _MAX_HEAD)
    if head is None:
        return Revision(vcs="git", note="HEAD could not be read")
    text = head.decode("ascii", errors="replace").strip()
    if _OBJECT_ID.match(text):
        return Revision(vcs="git", commit=text, ref=None, note=_DIRTY_NOTE)
    if not text.startswith("ref: "):
        return Revision(vcs="git", note="HEAD has an unexpected format")
    ref = text[len("ref: ") :].strip()
    if not _valid_ref(ref):
        return Revision(vcs="git", note="HEAD points to an invalid ref name")

    loose = read_small_file(backend, root, [".git", *ref.split("/")], _MAX_HEAD)
    commit = loose.decode("ascii", errors="replace").strip() if loose else None
    if commit is None or not _OBJECT_ID.match(commit):
        commit = _from_packed_refs(backend, root, ref)
    if commit is None:
        return Revision(vcs="git", ref=ref, note="branch has no commits yet")
    return Revision(vcs="git", commit=commit, ref=ref, note=_DIRTY_NOTE)


def _from_packed_refs[H](backend: Backend[H], root: H, ref: str) -> str | None:
    packed = read_small_file(backend, root, [".git", "packed-refs"], _MAX_PACKED_REFS)
    if packed is None:
        return None
    for line in packed.decode("utf-8", errors="replace").splitlines():
        if line.startswith(("#", "^")):
            continue
        object_id, _, name = line.partition(" ")
        if name.strip() == ref and _OBJECT_ID.match(object_id):
            return object_id
    return None
