"""Human approval as a small state machine stored in SQLite.

    pending -> approved -> consumed
    pending -> rejected
    pending | approved -> expired

Every transition is one conditional UPDATE, so of two concurrent attempts exactly one succeeds,
also across processes. Its audit event is stored in the same transaction. Raw arguments are never
stored: the approval holds a hash of the exact call and a redacted copy for the reviewer. The agent
sends the call again and the hash must match.
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from collections.abc import Callable
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

from mcp_shield.audit.redaction import redact
from mcp_shield.audit.store import AuditEvent, AuditLog, EventType
from mcp_shield.database import Database
from mcp_shield.models import Finding, Identity


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CONSUMED = "consumed"


class Approval(BaseModel):
    id: str
    fingerprint: str
    status: ApprovalStatus
    client_id: str
    role: str
    tool_ref: str
    arguments: Any
    findings: list[Finding]
    policy_rule: str | None
    reason: str
    correlation_id: str
    created_at: float
    expires_at: float
    decided_at: float | None
    decided_by: str | None
    decision_note: str | None
    consumed_at: float | None


class ApprovalError(Exception):
    """A decision could not be recorded."""


class ApprovalNotFoundError(ApprovalError):
    pass


class TooManyPendingError(ApprovalError):
    pass


class ApprovalService:
    def __init__(
        self,
        database: Database,
        audit: AuditLog,
        *,
        ttl_seconds: float = 600,
        max_pending_per_client: int = 20,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self._db = database
        self._audit = audit
        self.ttl_seconds = ttl_seconds
        self.max_pending = max_pending_per_client
        self._clock = clock

    @staticmethod
    def _load(row: sqlite3.Row) -> Approval:
        data = dict(row)
        data["arguments"] = json.loads(data.pop("arguments_redacted"))
        data["findings"] = json.loads(data["findings"])
        return Approval.model_validate(data)

    def _log(self, kind: EventType, approval: Approval, actor: str | None = None, **details: Any) -> None:
        self._audit.record(
            AuditEvent(
                type=kind,
                correlation_id=approval.correlation_id,
                client_id=approval.client_id,
                role=approval.role,
                tool_ref=approval.tool_ref,
                approval_id=approval.id,
                actor=actor,
                details=details,
            )
        )

    def get(self, approval_id: str) -> Approval | None:
        rows = self._db.query("SELECT * FROM approvals WHERE id = ?", (approval_id,))
        return self._load(rows[0]) if rows else None

    def list_approvals(self, status: ApprovalStatus | None = None, limit: int = 100) -> list[Approval]:
        self.expire_due()
        if status is None:
            rows = self._db.query("SELECT * FROM approvals ORDER BY created_at DESC LIMIT ?", (limit,))
        else:
            rows = self._db.query(
                "SELECT * FROM approvals WHERE status = ? ORDER BY created_at DESC LIMIT ?", (status, limit)
            )
        return [self._load(row) for row in rows]

    def count_pending(self) -> int:
        self.expire_due()
        return int(self._db.query("SELECT COUNT(*) FROM approvals WHERE status = 'pending'")[0][0])

    def latest_for(self, fingerprint: str) -> Approval | None:
        """The live approval for this exact call, or else its most recent decided one."""
        self.expire_due()
        rows = self._db.query(
            "SELECT * FROM approvals WHERE fingerprint = ? "
            "ORDER BY status IN ('pending','approved') DESC, created_at DESC LIMIT 1",
            (fingerprint,),
        )
        return self._load(rows[0]) if rows else None

    def recently_rejected(self, approval: Approval) -> bool:
        """A rejection stands for one TTL, so an agent cannot wear a reviewer down by asking again."""
        return (
            approval.status is ApprovalStatus.REJECTED
            and approval.decided_at is not None
            and self._clock() < approval.decided_at + self.ttl_seconds
        )

    def request(
        self,
        *,
        fingerprint: str,
        identity: Identity,
        tool_ref: str,
        arguments: dict[str, Any],
        findings: list[Finding],
        policy_rule: str | None,
        reason: str,
        correlation_id: str,
    ) -> Approval:
        """Create a pending approval, or return the live one for the same exact call."""
        self.expire_due()
        now = self._clock()
        approval_id = f"apr_{uuid.uuid4().hex[:20]}"
        with self._db.transaction() as connection:  # the audit event belongs to the same transaction
            live = connection.execute(
                "SELECT * FROM approvals WHERE fingerprint = ? AND status IN ('pending','approved')",
                (fingerprint,),
            ).fetchone()
            if live is not None:
                return self._load(live)
            pending = connection.execute(
                "SELECT COUNT(*) FROM approvals WHERE client_id = ? AND status = 'pending'",
                (identity.client_id,),
            ).fetchone()[0]
            if pending >= self.max_pending:
                raise TooManyPendingError(f"client already has {pending} pending approvals")
            connection.execute(
                "INSERT INTO approvals (id, fingerprint, status, client_id, role, tool_ref, arguments_redacted, "
                "findings, policy_rule, reason, correlation_id, created_at, expires_at) "
                "VALUES (?, ?, 'pending', ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    approval_id,
                    fingerprint,
                    identity.client_id,
                    identity.role,
                    tool_ref,
                    json.dumps(redact(arguments), ensure_ascii=False),
                    json.dumps([finding.model_dump(mode="json") for finding in findings]),
                    policy_rule,
                    reason,
                    correlation_id,
                    now,
                    now + self.ttl_seconds,
                ),
            )
            approval = self.get(approval_id)
            assert approval is not None  # noqa: S101 - inserted above
            self._log(EventType.APPROVAL_REQUESTED, approval, arguments=approval.arguments, why=reason)
        return approval

    def decide(self, approval_id: str, *, reviewer: str, approve: bool, note: str = "") -> Approval:
        """Record a reviewer's decision. The approval must still be pending and unexpired."""
        self.expire_due()
        current = self.get(approval_id)
        if current is None:
            raise ApprovalNotFoundError(approval_id)
        if reviewer == current.client_id:
            raise ApprovalError("A requester cannot decide on its own request.")
        now = self._clock()
        with self._db.transaction() as connection:
            changed = connection.execute(
                "UPDATE approvals SET status = ?, decided_at = ?, decided_by = ?, decision_note = ?, expires_at = ? "
                "WHERE id = ? AND status = 'pending' AND expires_at > ?",
                (
                    ApprovalStatus.APPROVED if approve else ApprovalStatus.REJECTED,
                    now,
                    reviewer,
                    str(redact(note)),
                    now + self.ttl_seconds,
                    approval_id,
                    now,
                ),
            ).rowcount
            updated = self.get(approval_id)
            assert updated is not None  # noqa: S101 - rows are never deleted
            if changed != 1:
                raise ApprovalError(f"This request is already {updated.status.value}.")
            kind = EventType.APPROVAL_APPROVED if approve else EventType.APPROVAL_REJECTED
            self._log(kind, updated, actor=reviewer, note=note)
        return updated

    def consume(self, approval_id: str, fingerprint: str) -> bool:
        """Spend an approval. Returns True for exactly one caller."""
        now = self._clock()
        with self._db.transaction() as connection:
            changed = connection.execute(
                "UPDATE approvals SET status = 'consumed', consumed_at = ? "
                "WHERE id = ? AND fingerprint = ? AND status = 'approved' AND expires_at > ?",
                (now, approval_id, fingerprint, now),
            ).rowcount
            if changed != 1:
                return False
            approval = self.get(approval_id)
            assert approval is not None  # noqa: S101 - rows are never deleted
            self._log(EventType.APPROVAL_CONSUMED, approval, decided_by=approval.decided_by)
        return True

    def expire_due(self) -> int:
        now = self._clock()
        due = "status IN ('pending','approved') AND expires_at <= ?"
        if not self._db.query(f"SELECT 1 FROM approvals WHERE {due} LIMIT 1", (now,)):  # noqa: S608 - constant
            return 0
        with self._db.transaction() as connection:
            rows = connection.execute(
                f"UPDATE approvals SET status = 'expired' WHERE {due} RETURNING *",  # noqa: S608 - constant
                (now,),
            ).fetchall()
            for row in rows:
                self._log(EventType.APPROVAL_EXPIRED, self._load(row))
        return len(rows)
