"""Domain types shared by all modules."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Severity(StrEnum):
    INFORMATIONAL = "informational"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"

    @property
    def rank(self) -> int:
        return list(Severity).index(self)


class RuleStrength(StrEnum):
    """How much a match proves. A deterministic rule states a fact; the others are heuristics."""

    DETERMINISTIC = "deterministic"
    STRONG = "strong"
    MODERATE = "moderate"
    WEAK = "weak"


class ThreatCategory(StrEnum):
    INSTRUCTION_INJECTION = "instruction_injection"
    CONCEALMENT = "concealment"
    SENSITIVE_ACCESS = "sensitive_access"
    EXFILTRATION = "exfiltration"
    POLICY_BYPASS = "policy_bypass"
    CROSS_TOOL = "cross_tool_influence"
    MISLEADING = "misleading_description"
    IDENTITY = "tool_identity"
    OBFUSCATION = "obfuscation"
    METADATA_CHANGE = "metadata_change"
    HYGIENE = "metadata_hygiene"


class Finding(BaseModel):
    model_config = ConfigDict(frozen=True)

    rule_id: str
    category: ThreatCategory
    severity: Severity
    strength: RuleStrength
    server: str
    tool: str
    location: str = Field(description="Metadata field the evidence came from, for example 'description'")
    evidence: str
    explanation: str
    recommendation: str


class ToolSpec(BaseModel):
    """Tool metadata exactly as the upstream server advertised it."""

    model_config = ConfigDict(frozen=True)

    server: str
    name: str
    title: str | None = None
    description: str = ""
    input_schema: dict[str, Any] = Field(default_factory=lambda: {"type": "object"})
    output_schema: dict[str, Any] | None = None
    annotations: dict[str, Any] | None = None

    @property
    def ref(self) -> str:
        """Identifier used in policies and audit records: ``server/tool``."""
        return f"{self.server}/{self.name}"

    @property
    def exposed_name(self) -> str:
        """Name shown to agents. Server IDs cannot contain ``__``, so the split is unambiguous."""
        return f"{self.server}__{self.name}"


class Identity(BaseModel):
    """An authenticated MCP client and the policy role it acts under."""

    model_config = ConfigDict(frozen=True)

    client_id: str
    role: str


class Decision(StrEnum):
    ALLOW = "allow"
    DENY = "deny"
    REQUIRE_APPROVAL = "require_approval"


class ReasonCode(StrEnum):
    """Stable machine-readable outcome reasons. Clients and tests rely on these values."""

    ALLOWED = "allowed"
    APPROVED = "approved"
    APPROVAL_REQUIRED = "approval_required"
    APPROVAL_REJECTED = "approval_rejected"
    APPROVAL_EXPIRED = "approval_expired"
    APPROVAL_USED = "approval_already_used"
    APPROVAL_MISMATCH = "approval_mismatch"
    TOO_MANY_PENDING = "too_many_pending_approvals"
    UNKNOWN_TOOL = "unknown_tool"
    INVALID_ARGUMENTS = "invalid_arguments"
    POLICY_DENIED = "policy_denied"
    INSPECTION_BLOCKED = "inspection_blocked"
    METADATA_CHANGED = "metadata_changed"
    NOT_TRUSTED = "tool_not_trusted"
    UPSTREAM_UNAVAILABLE = "upstream_unavailable"
    UPSTREAM_ERROR = "upstream_error"
    INTERNAL_ERROR = "internal_error"


class Execution(StrEnum):
    NOT_EXECUTED = "not_executed"
    SUCCEEDED = "succeeded"
    TOOL_ERROR = "tool_error"
    UNKNOWN = "unknown"
    """The request left the gateway but no answer came back. It may have executed, so it is never retried."""


class CallOutcome(BaseModel):
    """Everything the gateway decided and observed for one tool call."""

    correlation_id: str
    decision: Decision
    reason: ReasonCode
    message: str
    execution: Execution = Execution.NOT_EXECUTED
    tool_ref: str
    policy_rule: str | None = None
    approval_id: str | None = None
    findings: list[Finding] = Field(default_factory=list)
    result: dict[str, Any] | None = None
    gateway_ms: float = 0.0
    upstream_ms: float = 0.0
