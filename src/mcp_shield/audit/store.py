"""Append-only audit log in SQLite.

The application never updates or deletes events. Anyone with write access to the database file
still can, so this log is not tamper-proof.
"""

from __future__ import annotations

import csv
import io
import json
import sqlite3
import time
import uuid
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from mcp_shield.audit.redaction import redact
from mcp_shield.database import Database


class EventType(StrEnum):
    CALL_DECIDED = "tool_call.decided"
    CALL_COMPLETED = "tool_call.completed"
    APPROVAL_REQUESTED = "approval.requested"
    APPROVAL_APPROVED = "approval.approved"
    APPROVAL_REJECTED = "approval.rejected"
    APPROVAL_EXPIRED = "approval.expired"
    APPROVAL_CONSUMED = "approval.consumed"
    TOOL_BLOCKED = "tool.blocked"
    TOOL_TRUSTED = "tool.trusted"
    TOOL_CHANGED = "tool.changed"
    SERVER_CONNECTED = "server.connected"
    SERVER_FAILED = "server.failed"
    POLICY_RELOADED = "policy.reloaded"


class AuditEvent(BaseModel):
    seq: int = 0
    event_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    correlation_id: str = Field(default_factory=lambda: uuid.uuid4().hex)
    ts: float = Field(default_factory=time.time)
    type: EventType
    client_id: str | None = None
    role: str | None = None
    tool_ref: str | None = None
    decision: str | None = None
    reason: str | None = None
    approval_id: str | None = None
    actor: str | None = None
    execution: str | None = None
    latency_ms: float | None = None
    severity: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class AuditFilter(BaseModel):
    search: str = ""
    type: EventType | None = None
    decision: str | None = None
    client_id: str | None = None
    tool_ref: str | None = None
    correlation_id: str | None = None
    since: float | None = None
    until: float | None = None


COLUMNS = [name for name in AuditEvent.model_fields if name != "seq"]


def _csv_cell(value: Any) -> Any:
    """Neutralize spreadsheet formulas. Arguments come from agents and may start with ``=``."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


class AuditLog:
    def __init__(self, database: Database) -> None:
        self._db = database

    def record(self, event: AuditEvent) -> AuditEvent:
        """Store an event. Raises on failure so that callers can refuse to continue unaudited."""
        row = event.model_dump(mode="json", exclude={"seq"})
        for name in ("client_id", "tool_ref", "actor"):
            row[name] = redact(row[name])
        row["details"] = json.dumps(redact(row["details"]), ensure_ascii=False)
        marks = ", ".join("?" for _ in COLUMNS)
        with self._db.transaction() as connection:
            connection.execute(
                f"INSERT INTO audit_events ({', '.join(COLUMNS)}) VALUES ({marks})",  # noqa: S608 - constants
                tuple(row[name] for name in COLUMNS),
            )
        return event

    @staticmethod
    def _where(criteria: AuditFilter) -> tuple[str, list[object]]:
        clauses, values = ["1=1"], list[object]()
        for name in ("type", "decision", "client_id", "tool_ref", "correlation_id"):
            wanted = getattr(criteria, name)
            if wanted:
                clauses.append(f"{name} = ?")
                values.append(str(wanted))
        if criteria.since is not None:
            clauses.append("ts >= ?")
            values.append(criteria.since)
        if criteria.until is not None:
            clauses.append("ts <= ?")
            values.append(criteria.until)
        if criteria.search:
            escaped = criteria.search.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            fields = (
                "event_id",
                "correlation_id",
                "client_id",
                "tool_ref",
                "reason",
                "approval_id",
                "details",
            )
            clauses.append("(" + " OR ".join(f"{name} LIKE ? ESCAPE '\\'" for name in fields) + ")")
            values.extend([f"%{escaped}%"] * len(fields))
        return " AND ".join(clauses), values

    @staticmethod
    def _event(row: sqlite3.Row) -> AuditEvent:
        data = dict(row)
        data["details"] = json.loads(data["details"])
        return AuditEvent.model_validate(data)

    def search(
        self, criteria: AuditFilter | None = None, *, limit: int = 50, offset: int = 0
    ) -> tuple[list[AuditEvent], int]:
        """Return one page of events, newest first, and the total number of matches."""
        where, values = self._where(criteria or AuditFilter())
        total = self._db.query(f"SELECT COUNT(*) FROM audit_events WHERE {where}", tuple(values))[0][0]  # noqa: S608
        rows = self._db.query(
            f"SELECT * FROM audit_events WHERE {where} ORDER BY seq DESC LIMIT ? OFFSET ?",  # noqa: S608
            (*values, limit, offset),
        )
        return [self._event(row) for row in rows], int(total)

    def get(self, event_id: str) -> AuditEvent | None:
        rows = self._db.query("SELECT * FROM audit_events WHERE event_id = ?", (event_id,))
        return self._event(rows[0]) if rows else None

    def export(self, criteria: AuditFilter, file_format: str, limit: int = 50_000) -> str:
        events, _ = self.search(criteria, limit=limit)
        rows = [event.model_dump(mode="json") for event in events]
        for row in rows:
            row["timestamp"] = datetime.fromtimestamp(row["ts"], UTC).isoformat()
        if file_format == "json":
            return json.dumps(rows, indent=2, ensure_ascii=False)
        buffer = io.StringIO(newline="")
        writer = csv.DictWriter(buffer, fieldnames=["seq", "timestamp", *COLUMNS])
        writer.writeheader()
        for row in rows:
            row["details"] = json.dumps(row["details"], ensure_ascii=False)
            writer.writerow({key: _csv_cell(value) for key, value in row.items()})
        return buffer.getvalue()

    def overview(self, since: float) -> dict[str, Any]:
        """Aggregate decisions and latency from stored events."""
        decisions = {
            row["decision"]: row["n"]
            for row in self._db.query(
                "SELECT decision, COUNT(*) AS n FROM audit_events WHERE type = ? AND ts >= ? GROUP BY decision",
                (EventType.CALL_DECIDED, since),
            )
        }
        reasons = {
            row["reason"]: row["n"]
            for row in self._db.query(
                "SELECT reason, COUNT(*) AS n FROM audit_events WHERE type = ? AND ts >= ? AND decision = 'deny' "
                "GROUP BY reason ORDER BY n DESC",
                (EventType.CALL_DECIDED, since),
            )
        }
        latencies = [
            row["latency_ms"]
            for row in self._db.query(
                "SELECT latency_ms FROM audit_events WHERE type = ? AND ts >= ? AND latency_ms IS NOT NULL "
                "ORDER BY latency_ms",
                (EventType.CALL_DECIDED, since),
            )
        ]

        def percentile(fraction: float) -> float | None:
            if not latencies:
                return None
            return float(latencies[min(len(latencies) - 1, int(fraction * len(latencies)))])

        return {
            "total": sum(decisions.values()),
            "allowed": decisions.get("allow", 0),
            "blocked": decisions.get("deny", 0),
            "held": decisions.get("require_approval", 0),
            "deny_reasons": reasons,
            "latency_p50_ms": percentile(0.5),
            "latency_p95_ms": percentile(0.95),
        }

    def timeline(self, since: float, buckets: int = 24) -> list[dict[str, Any]]:
        """Count decisions in equal time buckets from ``since`` until now."""
        now = time.time()
        width = max((now - since) / buckets, 0.001)
        result = [
            {"ts": since + index * width, "allow": 0, "deny": 0, "require_approval": 0} for index in range(buckets)
        ]
        rows = self._db.query(
            "SELECT MIN(CAST((ts - ?) / ? AS INTEGER), ?) AS bucket, decision, COUNT(*) AS n FROM audit_events "
            "WHERE type = ? AND ts >= ? GROUP BY bucket, decision",
            (since, width, buckets - 1, EventType.CALL_DECIDED, since),
        )
        for row in rows:
            result[row["bucket"]][row["decision"]] = row["n"]
        return result
