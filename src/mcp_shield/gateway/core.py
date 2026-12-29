"""The authorization pipeline that every tool call passes through."""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from pathlib import Path
from types import TracebackType
from typing import Any, Self

from mcp_shield.approval import Approval, ApprovalService, ApprovalStatus, TooManyPendingError
from mcp_shield.audit import AuditEvent, AuditLog, EventType
from mcp_shield.config import ShieldConfig
from mcp_shield.database import Database
from mcp_shield.gateway.registry import ToolRecord, ToolRegistry, ToolStatus
from mcp_shield.gateway.upstream import UpstreamConnection, UpstreamError, UpstreamResultUnknownError
from mcp_shield.gateway.validation import ArgumentsInvalidError, validate_arguments
from mcp_shield.hashing import call_fingerprint
from mcp_shield.models import CallOutcome, Decision, Execution, Identity, ReasonCode
from mcp_shield.policy import PolicyDecision, PolicyEngine, load_policy
from mcp_shield.yaml_loader import ConfigurationError

logger = logging.getLogger(__name__)
_POLICY = "policy"

_STATUS_REASON = {
    ToolStatus.BLOCKED: (ReasonCode.INSPECTION_BLOCKED, "Inspection found a blocking problem in the tool metadata."),
    ToolStatus.CHANGED: (
        ReasonCode.METADATA_CHANGED,
        "The tool changed after it was trusted. A reviewer must check it.",
    ),
    ToolStatus.UNTRUSTED: (ReasonCode.NOT_TRUSTED, "A reviewer has not accepted this tool yet."),
}
_APPROVAL_REASON = {
    ApprovalStatus.REJECTED: (ReasonCode.APPROVAL_REJECTED, "A reviewer rejected this call."),
    ApprovalStatus.EXPIRED: (ReasonCode.APPROVAL_EXPIRED, "The approval expired before it was used."),
    ApprovalStatus.CONSUMED: (ReasonCode.APPROVAL_USED, "This approval was already used once."),
}


class _Refused(Exception):
    """Ends the pipeline without execution."""

    def __init__(
        self,
        reason: ReasonCode,
        message: str,
        *,
        decision: Decision = Decision.DENY,
        approval_id: str | None = None,
    ) -> None:
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.decision = decision
        self.approval_id = approval_id


class _Call:
    """Mutable state of one call while it moves through the pipeline."""

    def __init__(self, identity: Identity, exposed_name: str, arguments: dict[str, Any]) -> None:
        self.identity = identity
        self.exposed_name = exposed_name
        self.arguments = arguments
        self.correlation_id = uuid.uuid4().hex
        self.started = time.perf_counter()
        self.waited = 0.0
        self.record: ToolRecord | None = None
        self.policy: PolicyDecision | None = None

    @property
    def tool_ref(self) -> str:
        return self.record.spec.ref if self.record else self.exposed_name[:200]

    def elapsed_ms(self) -> float:
        """Gateway time so far, without time spent waiting for a human."""
        return (time.perf_counter() - self.started - self.waited) * 1000


class ShieldGateway:
    def __init__(self, config: ShieldConfig) -> None:
        self.config = config
        self.started_at = time.time()
        self.database = Database(config.database)
        self._policy_revision = self.database.revision(_POLICY)
        self.policy_engine = PolicyEngine(load_policy(config.policy))
        self._check_roles(self.policy_engine)
        self.policy_loaded_at = time.time()
        self.audit = AuditLog(self.database)
        self.approvals = ApprovalService(
            self.database,
            self.audit,
            ttl_seconds=config.approval.ttl_seconds,
            max_pending_per_client=config.approval.max_pending_per_client,
        )
        self.connections = {
            server_id: UpstreamConnection(server_id, server, config.limits)
            for server_id, server in config.servers.items()
        }
        self.registry = ToolRegistry(self.connections, self.database, self.audit, config.inspection, config.trust)

    def _check_roles(self, engine: PolicyEngine) -> None:
        unknown = sorted({client.role for client in self.config.clients} - set(engine.policy.roles))
        if unknown:
            raise ConfigurationError(f"clients use roles that the policy does not define: {unknown}")

    async def __aenter__(self) -> Self:
        errors = await self.registry.refresh_all()
        for server_id, error in errors.items():
            logger.warning("Server %s is not available: %s", server_id, error)
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None, traceback: TracebackType | None
    ) -> None:
        await asyncio.gather(*(connection.close() for connection in self.connections.values()))
        self.database.close()

    def reload_policy(self, actor: str) -> None:
        """Load the policy file again. An invalid file raises and leaves the running policy in force."""
        engine = self._load_policy()
        with self.database.transaction():
            self.audit.record(
                AuditEvent(type=EventType.POLICY_RELOADED, actor=actor, details={"name": engine.policy.name})
            )
            revision = self.database.bump(_POLICY)
        self._use_policy(engine, revision)

    def _load_policy(self) -> PolicyEngine:
        engine = PolicyEngine(load_policy(Path(self.config.policy)))
        self._check_roles(engine)
        return engine

    def _use_policy(self, engine: PolicyEngine, revision: int) -> None:
        self.policy_engine = engine
        self._policy_revision = revision
        self.policy_loaded_at = time.time()

    def _sync(self) -> None:
        """Follow a reload or a trust decision made by another process, for example the dashboard.

        When the policy file is not valid any more, this raises and calls are refused.
        """
        revision = self.database.revision(_POLICY)
        if revision != self._policy_revision:
            self._use_policy(self._load_policy(), revision)
        self.registry.sync()

    # --- discovery ------------------------------------------------------------------------------

    async def visible_tools(self, identity: Identity) -> list[ToolRecord]:
        """Tools an agent may see: trusted ones that its role could call with some arguments.

        Hiding the rest matters. A poisoned description acts on the model as soon as the model
        reads it, even when the tool is never called.
        """
        await self.registry.discover()
        self._sync()
        return [
            record
            for record in self.registry.records()
            if record.status is ToolStatus.AVAILABLE
            and self.policy_engine.may_ever_call(identity.role, record.spec.ref)
        ]

    # --- calls ----------------------------------------------------------------------------------

    async def call_tool(
        self,
        identity: Identity,
        exposed_name: str,
        arguments: dict[str, Any] | None = None,
        approval_id: str | None = None,
    ) -> CallOutcome:
        """Authorize and, only if everything passes, execute one call. Never raises for a denied call."""
        call = _Call(identity, exposed_name, dict(arguments or {}))
        used_approval: str | None = None
        try:
            used_approval = await self._authorize(call, approval_id)
            outcome = self._outcome(
                call,
                Decision.ALLOW,
                ReasonCode.APPROVED if used_approval else ReasonCode.ALLOWED,
                "A human approved this exact call."
                if used_approval
                else (call.policy.explanation if call.policy else ""),
                used_approval,
            )
            # Written before execution. If this fails, nothing runs.
            self._log_decision(call, outcome)
        except _Refused as refusal:
            outcome = self._outcome(call, refusal.decision, refusal.reason, refusal.message, refusal.approval_id)
            return self._log_refusal(call, outcome)
        except Exception:
            logger.exception("Call %s failed inside the gateway", call.correlation_id)
            outcome = self._outcome(
                call, Decision.DENY, ReasonCode.INTERNAL_ERROR, "The gateway could not authorize this call.", None
            )
            return self._log_refusal(call, outcome)
        return await self._execute(call, outcome)

    async def _authorize(self, call: _Call, approval_id: str | None) -> str | None:
        """Run all checks in order. Returns the ID of the approval that was spent, if one was needed."""
        self._sync()
        call.record = self.registry.by_exposed_name(call.exposed_name)
        if call.record is None:
            raise _Refused(ReasonCode.UNKNOWN_TOOL, "No such tool is registered.")
        self._require_available(call.record)

        try:
            validate_arguments(call.record.spec.input_schema, call.arguments, self.config.limits.max_argument_bytes)
        except ArgumentsInvalidError as error:
            raise _Refused(ReasonCode.INVALID_ARGUMENTS, f"Invalid arguments: {error}.") from error

        decision = self._evaluate(call)
        if self.config.trust.verify_before_call:
            await self._verify(call)
            decision = self._evaluate(call)  # the policy may have been reloaded while the server answered
        if decision.decision is Decision.ALLOW:
            return None
        return await self._require_approval(call, decision, approval_id)

    @staticmethod
    def _require_available(record: ToolRecord) -> None:
        if record.status is not ToolStatus.AVAILABLE:
            raise _Refused(*_STATUS_REASON[record.status])

    def _evaluate(self, call: _Call) -> PolicyDecision:
        assert call.record is not None  # noqa: S101 - set by _authorize
        self._sync()
        call.policy = self.policy_engine.evaluate(call.identity.role, call.record.spec.ref, call.arguments)
        if call.policy.decision is Decision.DENY:
            raise _Refused(ReasonCode.POLICY_DENIED, call.policy.explanation)
        return call.policy

    async def _verify(self, call: _Call) -> None:
        """Read the definition again. It must still be the one that was checked above."""
        assert call.record is not None  # noqa: S101 - set by _authorize
        checked = call.record
        try:
            await self.registry.refresh(checked.spec.server)
        except UpstreamError as error:
            raise _Refused(ReasonCode.UPSTREAM_UNAVAILABLE, str(error)) from error
        current = self.registry.get(checked.spec.ref)
        if current is None:
            raise _Refused(ReasonCode.UNKNOWN_TOOL, "The server no longer offers this tool.")
        call.record = current
        self._require_available(current)
        if current.fingerprint != checked.fingerprint:
            raise _Refused(ReasonCode.METADATA_CHANGED, "The tool changed during this call. List the tools again.")

    async def _require_approval(self, call: _Call, decision: PolicyDecision, approval_id: str | None) -> str:
        assert call.record is not None  # noqa: S101 - set by _authorize
        fingerprint = call_fingerprint(
            client_id=call.identity.client_id,
            role=call.identity.role,
            tool=call.record.spec,
            arguments=call.arguments,
        )
        if approval_id is not None:
            self.approvals.expire_due()
            approval = self.approvals.get(approval_id)
            if approval is None or approval.fingerprint != fingerprint:
                raise _Refused(ReasonCode.APPROVAL_MISMATCH, "The approval does not belong to this exact call.")
        else:
            approval = self.approvals.latest_for(fingerprint)
            if approval is not None and not (
                approval.status in (ApprovalStatus.PENDING, ApprovalStatus.APPROVED)
                or self.approvals.recently_rejected(approval)
            ):
                approval = None  # finished earlier: this is a new request
        if approval is None:
            try:
                approval = self.approvals.request(
                    fingerprint=fingerprint,
                    identity=call.identity,
                    tool_ref=call.record.spec.ref,
                    arguments=call.arguments,
                    findings=call.record.findings,
                    policy_rule=decision.rule_id,
                    reason=decision.explanation,
                    correlation_id=call.correlation_id,
                )
            except TooManyPendingError as error:
                raise _Refused(ReasonCode.TOO_MANY_PENDING, "Too many requests are waiting for approval.") from error
        if approval.status is ApprovalStatus.PENDING and self.config.approval.wait_seconds > 0:
            approval = await self._wait(call, approval)
            # Time passed, so policy and metadata are checked again before anything runs.
            await self._verify(call)
            self._evaluate(call)
        return self._spend(approval, fingerprint)

    async def _wait(self, call: _Call, approval: Approval) -> Approval:
        """Poll for a decision. The reviewer may be connected to another process, so the database is the signal."""
        begin = time.perf_counter()
        try:
            while time.perf_counter() - begin < self.config.approval.wait_seconds:
                await asyncio.sleep(0.25)
                self.approvals.expire_due()
                current = self.approvals.get(approval.id)
                if current is not None and current.status is not ApprovalStatus.PENDING:
                    return current
            return approval
        finally:
            call.waited += time.perf_counter() - begin

    def _spend(self, approval: Approval, fingerprint: str) -> str:
        if approval.status is ApprovalStatus.PENDING:
            raise _Refused(
                ReasonCode.APPROVAL_REQUIRED,
                "A human must approve this call. Send the identical call again after approval.",
                decision=Decision.REQUIRE_APPROVAL,
                approval_id=approval.id,
            )
        if approval.status is ApprovalStatus.APPROVED and self.approvals.consume(approval.id, fingerprint):
            return approval.id
        # A lost race or an expiry in this moment lands here with an outdated status, so read the final one.
        self.approvals.expire_due()
        latest = self.approvals.get(approval.id) or approval
        status = ApprovalStatus.CONSUMED if latest.status is ApprovalStatus.APPROVED else latest.status
        reason, message = _APPROVAL_REASON[status]
        raise _Refused(reason, message, approval_id=approval.id)

    async def _execute(self, call: _Call, outcome: CallOutcome) -> CallOutcome:
        assert call.record is not None  # noqa: S101 - set by _authorize
        spec = call.record.spec
        begin = time.perf_counter()
        update: dict[str, Any] = {"execution": Execution.UNKNOWN}
        error: str | None = None
        try:
            result = await self.connections[spec.server].call_tool(spec.name, call.arguments)
            update = {
                "execution": Execution.TOOL_ERROR if result.is_error else Execution.SUCCEEDED,
                "result": result.model_dump(mode="json", by_alias=True, exclude_none=True),
            }
        except UpstreamError as failure:
            error = str(failure)
            update = {"execution": Execution.NOT_EXECUTED, "reason": ReasonCode.UPSTREAM_UNAVAILABLE, "message": error}
        except UpstreamResultUnknownError as failure:
            error = str(failure)
            update = {
                "execution": Execution.UNKNOWN,
                "reason": ReasonCode.UPSTREAM_ERROR,
                "message": "The server did not return a result. The operation may have run, so it is not repeated.",
            }
        finally:
            # Also runs when the agent cancels: the event then records an unknown execution.
            upstream_ms = (time.perf_counter() - begin) * 1000
            outcome = outcome.model_copy(update={**update, "upstream_ms": upstream_ms})
            try:
                self._log_completion(call, outcome, error)
            except Exception:
                logger.exception("Completion of call %s could not be audited", call.correlation_id)
        return outcome

    # --- records --------------------------------------------------------------------------------

    def _outcome(
        self, call: _Call, decision: Decision, reason: ReasonCode, message: str, approval_id: str | None
    ) -> CallOutcome:
        return CallOutcome(
            correlation_id=call.correlation_id,
            decision=decision,
            reason=reason,
            message=message,
            tool_ref=call.tool_ref,
            policy_rule=call.policy.rule_id if call.policy else None,
            approval_id=approval_id,
            findings=call.record.findings if call.record else [],
            gateway_ms=call.elapsed_ms(),
        )

    def _log_refusal(self, call: _Call, outcome: CallOutcome) -> CallOutcome:
        """Record a refusal. The call stays refused even if the audit log is broken."""
        try:
            self._log_decision(call, outcome)
        except Exception:
            logger.exception("Refusal of call %s could not be audited", call.correlation_id)
        return outcome

    def _log_decision(self, call: _Call, outcome: CallOutcome) -> None:
        self.audit.record(
            AuditEvent(
                type=EventType.CALL_DECIDED,
                correlation_id=call.correlation_id,
                client_id=call.identity.client_id,
                role=call.identity.role,
                tool_ref=outcome.tool_ref,
                decision=outcome.decision,
                reason=outcome.reason,
                approval_id=outcome.approval_id,
                execution=None if outcome.decision is Decision.ALLOW else Execution.NOT_EXECUTED,
                latency_ms=round(outcome.gateway_ms, 3),
                details={
                    "arguments": call.arguments,
                    "message": outcome.message,
                    "policy_rule": outcome.policy_rule,
                    "policy_trace": call.policy.trace if call.policy else [],
                    "findings": [
                        {"rule_id": finding.rule_id, "severity": finding.severity.value} for finding in outcome.findings
                    ],
                },
            )
        )

    def _log_completion(self, call: _Call, outcome: CallOutcome, error: str | None) -> None:
        """Record how execution ended. Result content is not stored, only its size."""
        self.audit.record(
            AuditEvent(
                type=EventType.CALL_COMPLETED,
                correlation_id=call.correlation_id,
                client_id=call.identity.client_id,
                role=call.identity.role,
                tool_ref=outcome.tool_ref,
                decision=outcome.decision,
                reason=outcome.reason,
                approval_id=outcome.approval_id,
                execution=outcome.execution,
                latency_ms=round(outcome.upstream_ms, 3),
                details={"error": error, "result_bytes": len(str(outcome.result)) if outcome.result else 0},
            )
        )
