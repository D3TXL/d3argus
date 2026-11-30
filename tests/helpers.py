import hashlib
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest

from d3argus.config.models import ScopeConfig
from d3argus.workspace.manifest import ExclusionReason, SnapshotManifest
from d3argus.workspace.walker import build_manifest


def write(root: Path, rel: str, content: str | bytes = "print('hello')\n") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    # Always bytes: text mode would turn "\n" into "\r\n" on Windows and change the hashes.
    path.write_bytes(content if isinstance(content, bytes) else content.encode("utf-8"))
    return path


def symlink(target: Path | str, link: Path, *, directory: bool = False) -> None:
    link.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.symlink(target, link, target_is_directory=directory)
    except (OSError, NotImplementedError) as exc:  # Windows without symlink privilege
        pytest.skip(f"cannot create symlinks here: {exc}")


def manifest(root: Path, **scope: Any) -> SnapshotManifest:
    return build_manifest(root, ScopeConfig(**scope))


def paths(m: SnapshotManifest) -> list[str]:
    return [f.path for f in m.files]


def reasons(m: SnapshotManifest) -> dict[str, ExclusionReason]:
    return {e.path: e.reason for e in m.exclusions}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


SCAN_ID = UUID("00000000-0000-4000-8000-000000000001")
NOW = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def finding_payload(**overrides: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "finding_id": "5b0e4c8e-1f2a-4d7b-9a51-0c6f2b7e9d13",
        "fingerprint": "fp1:access_control:9c41e7a2",
        "scan_id": str(SCAN_ID),
        "repository_revision": {
            "vcs": "git",
            "commit": "a" * 40,
            "ref": "refs/heads/main",
            "dirty": None,
            "manifest_sha256": "b" * 64,
        },
        "title": "Invoice lookup is not scoped to the caller's organization",
        "description": "The handler loads an invoice by id without an organization filter.",
        "category": "tenant_isolation",
        "kind": "vulnerability",
        "cwe": ["CWE-639"],
        "severity": "high",
        "confidence": "medium",
        "verification_status": "probable",
        "locations": [
            {"path": "app/api/invoices/[id]/route.ts", "start_line": 14, "end_line": 19},
        ],
        "evidence": [
            {
                "kind": "code_span",
                "path": "app/api/invoices/[id]/route.ts",
                "start_line": 14,
                "end_line": 19,
                "quote": "const invoice = await db.invoice.findUnique({ where: { id } })",
                "sha256": "c" * 64,
            },
        ],
        "sources": [
            {
                "type": "role",
                "role_id": "BLUE-02",
                "provider": "anthropic",
                "model": "example-model",
                "prompt_version": "blue-02@1",
            },
        ],
        "first_seen": {"scan_id": str(SCAN_ID), "at": NOW.isoformat()},
        "last_seen": {"scan_id": str(SCAN_ID), "at": NOW.isoformat()},
    }
    payload.update(overrides)
    return payload
