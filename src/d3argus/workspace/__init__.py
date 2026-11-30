"""Safe, read-only access to the audited repository.

Everything that touches the audited file system lives in this package. Nothing here executes
code from the repository, follows symbolic links, or reads outside the audit root.
"""

from d3argus.workspace.manifest import ExclusionReason, SnapshotManifest
from d3argus.workspace.root import validate_root
from d3argus.workspace.walker import build_manifest

__all__ = ["ExclusionReason", "SnapshotManifest", "build_manifest", "validate_root"]
