"""SQLite access shared by the inventory, approval and audit stores."""

from __future__ import annotations

import sqlite3
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS tool_pins (
    tool_ref TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    spec TEXT NOT NULL,
    trusted_at REAL NOT NULL,
    trusted_by TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS approvals (
    id TEXT PRIMARY KEY,
    fingerprint TEXT NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('pending','approved','rejected','expired','consumed')),
    client_id TEXT NOT NULL,
    role TEXT NOT NULL,
    tool_ref TEXT NOT NULL,
    arguments_redacted TEXT NOT NULL,
    findings TEXT NOT NULL,
    policy_rule TEXT,
    reason TEXT NOT NULL,
    correlation_id TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    decided_at REAL,
    decided_by TEXT,
    decision_note TEXT,
    consumed_at REAL
);
-- At most one live approval can exist per exact call, whatever the process or thread.
CREATE UNIQUE INDEX IF NOT EXISTS approvals_live
    ON approvals (fingerprint) WHERE status IN ('pending','approved');
CREATE INDEX IF NOT EXISTS approvals_status ON approvals (status, created_at);
CREATE TABLE IF NOT EXISTS audit_events (
    seq INTEGER PRIMARY KEY AUTOINCREMENT,
    event_id TEXT NOT NULL UNIQUE,
    correlation_id TEXT NOT NULL,
    ts REAL NOT NULL,
    type TEXT NOT NULL,
    client_id TEXT,
    role TEXT,
    tool_ref TEXT,
    decision TEXT,
    reason TEXT,
    approval_id TEXT,
    actor TEXT,
    execution TEXT,
    latency_ms REAL,
    severity TEXT,
    details TEXT NOT NULL
);
-- Counters that tell other processes on the same database to load something again.
CREATE TABLE IF NOT EXISTS revisions (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS audit_ts ON audit_events (ts);
CREATE INDEX IF NOT EXISTS audit_correlation ON audit_events (correlation_id);
CREATE INDEX IF NOT EXISTS audit_type ON audit_events (type, ts);
"""


class Database:
    """One serialized connection per process. WAL mode lets a second process read and write too."""

    def __init__(self, path: Path | str) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._depth = 0
        self._connection = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None, timeout=10.0)
        self._connection.row_factory = sqlite3.Row
        self._connection.execute("PRAGMA journal_mode=WAL")
        self._connection.execute("PRAGMA synchronous=NORMAL")
        found = self._connection.execute("PRAGMA user_version").fetchone()[0]
        if found not in (0, SCHEMA_VERSION):
            self._connection.close()
            raise RuntimeError(f"Database schema version {found} is not supported (expected {SCHEMA_VERSION})")
        self._connection.executescript(SCHEMA)
        self._connection.execute(f"PRAGMA user_version={SCHEMA_VERSION}")

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Run a write transaction. ``BEGIN IMMEDIATE`` takes the write lock before any read.

        A nested use joins the outer transaction, so a state change and its audit event are stored
        together or not at all.
        """
        with self._lock:
            if self._depth:
                yield self._connection
                return
            self._connection.execute("BEGIN IMMEDIATE")
            self._depth = 1
            try:
                yield self._connection
                self._connection.execute("COMMIT")
            except BaseException:
                if self._connection.in_transaction:
                    self._connection.execute("ROLLBACK")
                raise
            finally:
                self._depth = 0

    def revision(self, name: str) -> int:
        rows = self.query("SELECT value FROM revisions WHERE name = ?", (name,))
        return int(rows[0][0]) if rows else 0

    def bump(self, name: str) -> int:
        with self.transaction() as connection:
            connection.execute(
                "INSERT INTO revisions (name, value) VALUES (?, 1) ON CONFLICT (name) DO UPDATE SET value = value + 1",
                (name,),
            )
            return self.revision(name)

    def query(self, sql: str, parameters: tuple[object, ...] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._connection.execute(sql, parameters).fetchall()

    def close(self) -> None:
        with self._lock:
            self._connection.close()
