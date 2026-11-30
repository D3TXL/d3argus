"""SQLite storage built on the standard library.

The schema is small and versioned with ``PRAGMA user_version``. A database written by a newer
d3argus is refused instead of being silently misread. See ADR-0009.
"""

import json
import os
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from d3argus.engine.lifecycle import AuditState, check_transition
from d3argus.errors import ConfigError
from d3argus.schemas.finding import Finding

SCHEMA_VERSION = 2

_SCHEMA = """
CREATE TABLE scans (
    id            TEXT PRIMARY KEY,
    created_at    TEXT NOT NULL,
    finished_at   TEXT,
    root          TEXT NOT NULL,
    state         TEXT NOT NULL,
    verdict       TEXT,
    commit_id     TEXT,
    content_sha256 TEXT,
    report_json   TEXT
);
CREATE INDEX scans_root ON scans(root, created_at);

CREATE TABLE transitions (
    scan_id    TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    seq        INTEGER NOT NULL,
    from_state TEXT NOT NULL,
    to_state   TEXT NOT NULL,
    at         TEXT NOT NULL,
    note       TEXT,
    PRIMARY KEY (scan_id, seq)
);

CREATE TABLE findings (
    scan_id      TEXT NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    finding_id   TEXT NOT NULL,
    fingerprint  TEXT NOT NULL,
    severity     TEXT NOT NULL,
    status       TEXT NOT NULL,
    first_seen   TEXT NOT NULL,
    payload      TEXT NOT NULL,
    PRIMARY KEY (scan_id, finding_id)
);
CREATE INDEX findings_fingerprint ON findings(fingerprint);
"""

_MIGRATIONS = {
    2: """
CREATE TABLE transfers (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    at           TEXT NOT NULL,
    provider     TEXT NOT NULL,
    model        TEXT NOT NULL,
    destination  TEXT NOT NULL,
    purpose      TEXT NOT NULL,
    scan_id      TEXT,
    bytes_sent   INTEGER NOT NULL,
    redactions   INTEGER NOT NULL,
    sha256       TEXT NOT NULL,
    input_tokens INTEGER,
    output_tokens INTEGER,
    outcome      TEXT NOT NULL
);
CREATE INDEX transfers_at ON transfers(at);
""",
}
"""Applied in order to bring an older database up to SCHEMA_VERSION."""


def _now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True)
class ScanRecord:
    id: str
    created_at: datetime
    finished_at: datetime | None
    root: str
    state: AuditState
    verdict: str | None
    commit_id: str | None
    finding_count: int


@dataclass(frozen=True)
class TransferRecord:
    """One request that left the machine. Content is never stored, only its size and hash."""

    at: datetime
    provider: str
    model: str
    destination: str
    purpose: str
    scan_id: str | None
    bytes_sent: int
    redactions: int
    sha256: str
    input_tokens: int | None
    output_tokens: int | None
    outcome: str


class Storage:
    def __init__(self, connection: sqlite3.Connection) -> None:
        self._db = connection

    @classmethod
    def open(cls, path: Path) -> "Storage":
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if not path.exists():
            fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            os.close(fd)
        connection = sqlite3.connect(path, isolation_level=None, timeout=10)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        storage = cls(connection)
        try:
            storage._migrate()
        except BaseException:
            connection.close()
            raise
        return storage

    def close(self) -> None:
        self._db.close()

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        self._db.execute("BEGIN IMMEDIATE")
        try:
            yield self._db
        except BaseException:
            self._db.execute("ROLLBACK")
            raise
        self._db.execute("COMMIT")

    def _migrate(self) -> None:
        version = self._db.execute("PRAGMA user_version").fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ConfigError(
                "the d3argus database was written by a newer version; upgrade d3argus to read it",
            )
        # executescript() commits any open transaction first, so each script carries its own.
        if version == 0:
            self._db.executescript(f"BEGIN;\n{_SCHEMA}\nPRAGMA user_version = 1;\nCOMMIT;")
            version = 1
        for target in range(version + 1, SCHEMA_VERSION + 1):
            self._db.executescript(
                f"BEGIN;\n{_MIGRATIONS[target]}\nPRAGMA user_version = {target};\nCOMMIT;",
            )

    # -- transfers ----------------------------------------------------------------------------

    def record_transfer(self, transfer: "TransferRecord") -> None:
        with self._tx() as db:
            db.execute(
                "INSERT INTO transfers (at, provider, model, destination, purpose, scan_id, "
                "bytes_sent, redactions, sha256, input_tokens, output_tokens, outcome) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    transfer.at.isoformat(),
                    transfer.provider,
                    transfer.model,
                    transfer.destination,
                    transfer.purpose,
                    transfer.scan_id,
                    transfer.bytes_sent,
                    transfer.redactions,
                    transfer.sha256,
                    transfer.input_tokens,
                    transfer.output_tokens,
                    transfer.outcome,
                ),
            )

    def transfers(self, limit: int = 100) -> list["TransferRecord"]:
        rows = self._db.execute(
            "SELECT * FROM transfers ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [
            TransferRecord(
                at=datetime.fromisoformat(row["at"]),
                provider=row["provider"],
                model=row["model"],
                destination=row["destination"],
                purpose=row["purpose"],
                scan_id=row["scan_id"],
                bytes_sent=row["bytes_sent"],
                redactions=row["redactions"],
                sha256=row["sha256"],
                input_tokens=row["input_tokens"],
                output_tokens=row["output_tokens"],
                outcome=row["outcome"],
            )
            for row in rows
        ]

    # -- scans --------------------------------------------------------------------------------

    def create_scan(self, scan_id: str, root: str) -> None:
        with self._tx() as db:
            db.execute(
                "INSERT INTO scans (id, created_at, root, state) VALUES (?, ?, ?, ?)",
                (scan_id, _now(), root, AuditState.CREATED.value),
            )

    def state(self, scan_id: str) -> AuditState:
        row = self._db.execute("SELECT state FROM scans WHERE id = ?", (scan_id,)).fetchone()
        if row is None:
            raise KeyError(scan_id)
        return AuditState(row["state"])

    def transition(self, scan_id: str, target: AuditState, note: str | None = None) -> None:
        with self._tx() as db:
            current = AuditState(
                db.execute("SELECT state FROM scans WHERE id = ?", (scan_id,)).fetchone()["state"],
            )
            check_transition(current, target)
            seq = db.execute(
                "SELECT COALESCE(MAX(seq), 0) + 1 FROM transitions WHERE scan_id = ?", (scan_id,)
            ).fetchone()[0]
            db.execute(
                "INSERT INTO transitions VALUES (?, ?, ?, ?, ?, ?)",
                (scan_id, seq, current.value, target.value, _now(), note),
            )
            db.execute("UPDATE scans SET state = ? WHERE id = ?", (target.value, scan_id))

    def transitions(self, scan_id: str) -> list[tuple[str, str, str | None]]:
        rows = self._db.execute(
            "SELECT from_state, to_state, note FROM transitions WHERE scan_id = ? ORDER BY seq",
            (scan_id,),
        )
        return [(r["from_state"], r["to_state"], r["note"]) for r in rows]

    def finish(
        self,
        scan_id: str,
        *,
        verdict: str,
        commit_id: str | None,
        content_sha256: str,
        report: dict[str, Any],
    ) -> None:
        with self._tx() as db:
            db.execute(
                "UPDATE scans SET finished_at = ?, verdict = ?, commit_id = ?, content_sha256 = ?,"
                " report_json = ? WHERE id = ?",
                (_now(), verdict, commit_id, content_sha256, json.dumps(report), scan_id),
            )

    def save_findings(self, scan_id: str, findings: list[Finding]) -> None:
        with self._tx() as db:
            db.executemany(
                "INSERT INTO findings VALUES (?, ?, ?, ?, ?, ?, ?)",
                [
                    (
                        scan_id,
                        str(f.finding_id),
                        f.fingerprint,
                        f.severity.value,
                        f.verification_status.value,
                        f.first_seen.model_dump_json(),
                        f.model_dump_json(),
                    )
                    for f in findings
                ],
            )

    def findings(self, scan_id: str) -> list[Finding]:
        rows = self._db.execute(
            "SELECT payload FROM findings WHERE scan_id = ? ORDER BY rowid", (scan_id,)
        )
        return [Finding.model_validate_json(r["payload"]) for r in rows]

    def report(self, scan_id: str) -> dict[str, Any] | None:
        row = self._db.execute("SELECT report_json FROM scans WHERE id = ?", (scan_id,)).fetchone()
        if row is None or row["report_json"] is None:
            return None
        report: dict[str, Any] = json.loads(row["report_json"])
        return report

    def first_seen_by_fingerprint(self, root: str, exclude_scan: str) -> dict[str, str]:
        """Earliest sighting (as stored JSON) of each fingerprint in earlier audits of ``root``."""
        rows = self._db.execute(
            "SELECT f.fingerprint, f.first_seen FROM findings f JOIN scans s ON s.id = f.scan_id"
            " WHERE s.root = ? AND s.id != ? ORDER BY s.created_at",
            (root, exclude_scan),
        )
        seen: dict[str, str] = {}
        for row in rows:
            seen.setdefault(row["fingerprint"], row["first_seen"])
        return seen

    def previous_scan(self, root: str, before_scan: str) -> str | None:
        row = self._db.execute(
            "SELECT id FROM scans WHERE root = ? AND id != ? AND verdict IS NOT NULL"
            " ORDER BY created_at DESC LIMIT 1",
            (root, before_scan),
        ).fetchone()
        return None if row is None else str(row["id"])

    def fingerprints(self, scan_id: str) -> set[str]:
        rows = self._db.execute("SELECT fingerprint FROM findings WHERE scan_id = ?", (scan_id,))
        return {r["fingerprint"] for r in rows}

    def list_scans(self, limit: int = 20) -> list[ScanRecord]:
        rows = self._db.execute(
            "SELECT s.*, (SELECT COUNT(*) FROM findings f WHERE f.scan_id = s.id) AS n"
            " FROM scans s ORDER BY s.created_at DESC LIMIT ?",
            (limit,),
        )
        return [self._record(r) for r in rows]

    def resolve(self, prefix: str) -> str:
        """Find a scan by id or unique id prefix (at least 6 characters)."""
        if len(prefix) < 6:
            raise ConfigError("use at least 6 characters of the scan id")
        escaped = prefix.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        rows = self._db.execute(
            "SELECT id FROM scans WHERE id LIKE ? ESCAPE '\\'", (escaped + "%",)
        ).fetchall()
        if not rows:
            raise ConfigError(f"no audit with id {prefix!r}")
        if len(rows) > 1:
            raise ConfigError(f"{prefix!r} matches several audits; use more characters")
        return str(rows[0]["id"])

    def delete_scan(self, scan_id: str) -> None:
        with self._tx() as db:
            db.execute("DELETE FROM scans WHERE id = ?", (scan_id,))

    @staticmethod
    def _record(row: sqlite3.Row) -> ScanRecord:
        return ScanRecord(
            id=row["id"],
            created_at=datetime.fromisoformat(row["created_at"]),
            finished_at=datetime.fromisoformat(row["finished_at"]) if row["finished_at"] else None,
            root=row["root"],
            state=AuditState(row["state"]),
            verdict=row["verdict"],
            commit_id=row["commit_id"],
            finding_count=row["n"],
        )
