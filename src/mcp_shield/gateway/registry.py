"""Tool inventory: discovery, inspection results and trust in tool metadata."""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import time
from collections import defaultdict
from enum import StrEnum

from pydantic import BaseModel

from mcp_shield.audit.store import AuditEvent, AuditLog, EventType
from mcp_shield.config import InspectionConfig, TrustConfig
from mcp_shield.database import Database
from mcp_shield.gateway.upstream import UpstreamConnection, UpstreamError
from mcp_shield.hashing import tool_fingerprint
from mcp_shield.inspection import InspectionEngine, highest_severity
from mcp_shield.inspection.text import skeleton
from mcp_shield.models import Finding, ToolSpec

logger = logging.getLogger(__name__)

FIRST_USE = "first-use"
_PINS = "tool_pins"
_RETRY_SECONDS = 5.0


class ToolStatus(StrEnum):
    AVAILABLE = "available"
    BLOCKED = "blocked"
    CHANGED = "changed"
    UNTRUSTED = "untrusted"


class ToolRecord(BaseModel):
    spec: ToolSpec
    fingerprint: str
    findings: list[Finding]
    status: ToolStatus
    trusted_by: str | None = None
    trusted_at: float | None = None
    trusted_spec: ToolSpec | None = None
    discovered_at: float


class Pin(BaseModel):
    fingerprint: str
    spec: ToolSpec
    trusted_at: float
    trusted_by: str


class ToolRegistry:
    def __init__(
        self,
        connections: dict[str, UpstreamConnection],
        database: Database,
        audit: AuditLog,
        inspection: InspectionConfig,
        trust: TrustConfig,
        engine: InspectionEngine | None = None,
    ) -> None:
        self.connections = connections
        self._db = database
        self._audit = audit
        self._inspection = inspection
        self._trust = trust
        self._engine = engine or InspectionEngine()
        self._specs: dict[str, list[ToolSpec]] = {}
        self._records: dict[str, ToolRecord] = {}
        self._announced: dict[str, tuple[str, ToolStatus]] = {}
        # One refresh per server at a time, so an older answer can never replace a newer one.
        self._locks = {server_id: asyncio.Lock() for server_id in connections}
        self._shared: dict[str, asyncio.Task[None]] = {}
        self._failed_at: dict[str, float] = {}
        self._pin_revision = database.revision(_PINS)

    # --- lookup ---------------------------------------------------------------------------------

    def records(self) -> list[ToolRecord]:
        return sorted(self._records.values(), key=lambda record: record.spec.ref)

    def get(self, ref: str) -> ToolRecord | None:
        return self._records.get(ref)

    def by_exposed_name(self, name: str) -> ToolRecord | None:
        server, separator, tool = name.partition("__")
        return self._records.get(f"{server}/{tool}") if separator else None

    # --- discovery ------------------------------------------------------------------------------

    async def refresh(self, server_id: str) -> None:
        """Read one server's tools again. On failure its tools disappear from the inventory."""
        async with self._locks[server_id]:
            await self._refresh(server_id)

    async def _refresh(self, server_id: str) -> None:
        connection = self.connections[server_id]
        was_connected = connection.connected
        try:
            specs = await connection.list_tools()
        except UpstreamError:
            self._failed_at[server_id] = time.monotonic()
            known = server_id in self._specs
            self._drop(server_id)
            if known or was_connected or not self._records:
                # Only the kind of error is stored: its text is written by the server.
                kind = (connection.last_error or "").partition(":")[0]
                self._server_event(EventType.SERVER_FAILED, server_id, {"error": kind})
            self._rebuild()
            raise
        self._failed_at.pop(server_id, None)
        if not was_connected:
            self._server_event(
                EventType.SERVER_CONNECTED,
                server_id,
                {"protocol_version": connection.protocol_version, "tools": len(specs)},
            )
        # ``repr`` as well, because Python treats True, 1 and 1.0 as equal.
        if specs != self._specs.get(server_id) or repr(specs) != repr(self._specs[server_id]):
            self._specs[server_id] = specs
            try:
                self._rebuild()
            except BaseException:
                # Never keep the assessment of an older definition. The next refresh starts over.
                self._drop(server_id)
                raise

    def _drop(self, server_id: str) -> None:
        """Forget a server's tools. Works in memory only, so it cannot fail."""
        self._specs.pop(server_id, None)
        self._records = {ref: item for ref, item in self._records.items() if item.spec.server != server_id}

    def sync(self) -> None:
        """Apply trust decisions that another process made on the same database."""
        revision = self._db.revision(_PINS)
        if revision != self._pin_revision:
            self._rebuild()
            self._pin_revision = revision

    async def discover(self) -> None:
        """Refresh for ``tools/list``. Simultaneous requests share one answer per server.

        A server that just failed is skipped for a moment. Otherwise one hanging server would slow
        down every agent. Calls do not use this path: they always read the definition themselves.
        """

        async def one(server_id: str) -> None:
            if time.monotonic() - self._failed_at.get(server_id, -_RETRY_SECONDS) < _RETRY_SECONDS:
                return
            task = self._shared.get(server_id)
            if task is None or task.done():
                task = self._shared[server_id] = asyncio.create_task(self.refresh(server_id))
            with contextlib.suppress(UpstreamError):
                await asyncio.shield(task)

        await asyncio.gather(*(one(server_id) for server_id in self.connections))

    async def refresh_all(self) -> dict[str, str]:
        """Refresh every server in parallel. Returns errors by server; one failure affects only that server."""
        ids = list(self.connections)
        results = await asyncio.gather(*(self.refresh(item) for item in ids), return_exceptions=True)
        errors: dict[str, str] = {}
        for server_id, result in zip(ids, results, strict=True):
            if isinstance(result, UpstreamError):
                errors[server_id] = str(result)
            elif isinstance(result, BaseException):
                raise result
        return errors

    def _server_event(self, kind: EventType, server_id: str, details: dict[str, object]) -> None:
        self._audit.record(AuditEvent(type=kind, details={"server": server_id, **details}))

    # --- inspection and trust ---------------------------------------------------------------------

    def _pins(self, ref: str | None = None) -> dict[str, Pin]:
        return {
            row["tool_ref"]: Pin(
                fingerprint=row["fingerprint"],
                spec=ToolSpec.model_validate_json(row["spec"]),
                trusted_at=row["trusted_at"],
                trusted_by=row["trusted_by"],
            )
            for row in self._db.query("SELECT * FROM tool_pins WHERE ? IS NULL OR tool_ref = ?", (ref, ref))
        }

    def _save_pin(self, spec: ToolSpec, fingerprint: str, actor: str) -> Pin:
        """Store a trusted definition. First use never replaces a pin that another process stored meanwhile."""
        conflict = (
            "NOTHING"
            if actor == FIRST_USE
            else "UPDATE SET fingerprint = excluded.fingerprint, spec = excluded.spec, "
            "trusted_at = excluded.trusted_at, trusted_by = excluded.trusted_by"
        )
        with self._db.transaction() as connection:
            connection.execute(
                "INSERT INTO tool_pins (tool_ref, fingerprint, spec, trusted_at, trusted_by) "  # noqa: S608 - constant
                f"VALUES (?, ?, ?, ?, ?) ON CONFLICT (tool_ref) DO {conflict}",
                (spec.ref, fingerprint, json.dumps(spec.model_dump(mode="json")), time.time(), actor),
            )
            return self._pins(spec.ref)[spec.ref]

    def _rebuild(self) -> None:
        """Inspect all tools again. Peers matter, so one server's change can affect another's findings."""
        pins = self._pins()
        order = [server_id for server_id in self.connections if server_id in self._specs]
        records: dict[str, ToolRecord] = {}
        # Only names that look alike are compared. Comparing all pairs would take minutes for long lists.
        similar: dict[str, list[ToolSpec]] = defaultdict(list)
        for server_id in order:
            keys = {spec.name: skeleton(spec.name) or spec.name for spec in self._specs[server_id]}
            for spec in self._specs[server_id]:
                similar[keys[spec.name]].append(spec)
            for spec in self._specs[server_id]:
                try:
                    record = self._assess(spec, similar[keys[spec.name]], pins.get(spec.ref))
                except ValueError:
                    logger.warning("Tool %s has metadata that cannot be hashed and is ignored", spec.ref)
                    continue
                records[spec.ref] = record
        self._records = records
        for record in records.values():
            self._announce(record)

    def _assess(self, spec: ToolSpec, peers: list[ToolSpec], pin: Pin | None) -> ToolRecord:
        fingerprint = tool_fingerprint(spec)
        findings: list[Finding] = []
        if self._inspection.enabled:
            findings = self._engine.inspect(spec, peers, pin.spec if pin else None)
        worst = highest_severity(findings)
        blocking = worst is not None and worst.rank >= self._inspection.block_at.rank
        if pin is None and self._trust.on_first_use and not blocking:
            pin = self._save_pin(spec, fingerprint, FIRST_USE)
        if pin is not None and pin.fingerprint != fingerprint:
            status = ToolStatus.CHANGED
        elif pin is not None and pin.trusted_by != FIRST_USE:
            status = ToolStatus.AVAILABLE  # a reviewer accepted exactly this definition, findings included
        elif blocking:
            status = ToolStatus.BLOCKED
        elif pin is None:
            status = ToolStatus.UNTRUSTED
        else:
            status = ToolStatus.AVAILABLE
        return ToolRecord(
            spec=spec,
            fingerprint=fingerprint,
            findings=findings,
            status=status,
            trusted_by=pin.trusted_by if pin else None,
            trusted_at=pin.trusted_at if pin else None,
            trusted_spec=pin.spec if pin and pin.fingerprint != fingerprint else None,
            discovered_at=time.time(),
        )

    def _announce(self, record: ToolRecord) -> None:
        """Write one audit event when a tool enters a blocked or changed state."""
        state = (record.fingerprint, record.status)
        if self._announced.get(record.spec.ref) == state:
            return
        if record.status in (ToolStatus.BLOCKED, ToolStatus.CHANGED):
            worst = highest_severity(record.findings)
            self._audit.record(
                AuditEvent(
                    type=EventType.TOOL_CHANGED if record.status is ToolStatus.CHANGED else EventType.TOOL_BLOCKED,
                    tool_ref=record.spec.ref,
                    severity=worst.value if worst else None,
                    details={"rules": sorted({finding.rule_id for finding in record.findings})},
                )
            )
        self._announced[record.spec.ref] = state

    def trust(self, ref: str, fingerprint: str, actor: str) -> ToolRecord:
        """Accept the exact definition a reviewer looked at. A newer definition is refused."""
        record = self._records.get(ref)
        if record is None:
            raise KeyError(ref)
        if record.fingerprint != fingerprint:
            raise ValueError("The tool changed again after it was displayed. Review the current version.")
        with self._db.transaction():
            self._save_pin(record.spec, record.fingerprint, actor)
            self._audit.record(
                AuditEvent(
                    type=EventType.TOOL_TRUSTED,
                    tool_ref=ref,
                    actor=actor,
                    details={"fingerprint": fingerprint, "previous_status": record.status.value},
                )
            )
            self._db.bump(_PINS)
        self._rebuild()
        return self._records[ref]
