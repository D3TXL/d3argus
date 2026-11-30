import os
import sqlite3
import stat
from collections.abc import Iterator
from pathlib import Path
from uuid import uuid4

import pytest

from d3argus.engine.lifecycle import AuditState, InvalidTransitionError
from d3argus.errors import ConfigError
from d3argus.schemas.finding import Finding
from d3argus.storage.db import SCHEMA_VERSION, Storage
from tests.helpers import finding_payload


@pytest.fixture
def storage(tmp_path: Path) -> Iterator[Storage]:
    db = Storage.open(tmp_path / "data" / "d3argus.db")
    yield db
    db.close()


def test_database_file_is_private(tmp_path: Path) -> None:
    path = tmp_path / "data" / "d3argus.db"
    Storage.open(path).close()
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_lifecycle_is_persisted_and_enforced(storage: Storage) -> None:
    sid = str(uuid4())
    storage.create_scan(sid, "/repo")
    storage.transition(sid, AuditState.SNAPSHOT)
    with pytest.raises(InvalidTransitionError):
        storage.transition(sid, AuditState.REPORTING)
    storage.transition(sid, AuditState.FAILED, "boom")
    assert storage.state(sid) is AuditState.FAILED
    assert storage.transitions(sid) == [
        ("created", "snapshot", None),
        ("snapshot", "failed", "boom"),
    ]


def test_findings_round_trip_and_history(storage: Storage) -> None:
    first, second = str(uuid4()), str(uuid4())
    for sid in (first, second):
        storage.create_scan(sid, "/repo")
    finding = Finding.model_validate(finding_payload(scan_id=first))
    storage.save_findings(first, [finding])
    storage.finish(first, verdict="blocked", commit_id=None, content_sha256="a" * 64, report={})
    assert storage.findings(first) == [finding]
    assert storage.previous_scan("/repo", second) == first
    assert finding.fingerprint in storage.first_seen_by_fingerprint("/repo", second)
    assert storage.fingerprints(first) == {finding.fingerprint}


def test_scan_ids_resolve_by_unique_prefix(storage: Storage) -> None:
    sid = "abcdef12-0000-4000-8000-000000000000"
    storage.create_scan(sid, "/repo")
    assert storage.resolve("abcdef12") == sid
    with pytest.raises(ConfigError, match="at least 6"):
        storage.resolve("abc")
    with pytest.raises(ConfigError, match="no audit"):
        storage.resolve("ffffff")
    with pytest.raises(ConfigError, match="no audit"):
        storage.resolve("abcde%")


def test_deleting_a_scan_removes_its_findings(storage: Storage) -> None:
    sid = str(uuid4())
    storage.create_scan(sid, "/repo")
    storage.save_findings(sid, [Finding.model_validate(finding_payload(scan_id=sid))])
    storage.delete_scan(sid)
    assert storage.findings(sid) == []
    assert storage.list_scans() == []


def test_newer_schema_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "d3argus.db"
    Storage.open(path).close()
    db = sqlite3.connect(path)
    db.execute(f"PRAGMA user_version = {SCHEMA_VERSION + 1}")
    db.commit()
    db.close()
    with pytest.raises(ConfigError, match="newer version"):
        Storage.open(path)
