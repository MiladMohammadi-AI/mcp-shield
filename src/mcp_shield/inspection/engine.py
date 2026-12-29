"""Runs the rules over tool metadata. A rule failure produces a blocking finding, never silence."""

from __future__ import annotations

import logging
from collections.abc import Iterable, Sequence

from mcp_shield.inspection.rules import RULES, InspectionContext, Rule
from mcp_shield.inspection.text import MetadataTooLargeError, text_fields
from mcp_shield.models import Finding, RuleStrength, Severity, ThreatCategory, ToolSpec

logger = logging.getLogger(__name__)


def _uninspectable(tool: ToolSpec, evidence: str) -> Finding:
    return Finding(
        rule_id="ENG-001",
        category=ThreatCategory.OBFUSCATION,
        severity=Severity.CRITICAL,
        strength=RuleStrength.DETERMINISTIC,
        server=tool.server,
        tool=tool.name,
        location="metadata",
        evidence=evidence,
        explanation="The metadata could not be inspected completely, so the tool is treated as unsafe.",
        recommendation="Keep the tool blocked and inspect its definition by hand.",
    )


class InspectionEngine:
    def __init__(self, rules: Sequence[Rule] = RULES) -> None:
        self.rules = tuple(rules)

    def inspect(
        self, tool: ToolSpec, peers: Iterable[ToolSpec] = (), pinned: ToolSpec | None = None
    ) -> list[Finding]:
        """Return all findings for one tool, most severe first."""
        try:
            fields = text_fields(tool)
        except MetadataTooLargeError as error:
            return [_uninspectable(tool, str(error))]
        context = InspectionContext(
            fields=fields, peers=[peer for peer in peers if peer.ref != tool.ref], pinned=pinned
        )
        findings: list[Finding] = []
        for rule in self.rules:
            try:
                findings.extend(rule.run(tool, context))
            except Exception:
                logger.exception("Inspection rule %s failed for %s", rule.id, tool.ref)
                findings.append(_uninspectable(tool, f"rule {rule.id} raised an error"))
        return sorted(findings, key=lambda finding: -finding.severity.rank)


def highest_severity(findings: Iterable[Finding]) -> Severity | None:
    return max((finding.severity for finding in findings), key=lambda severity: severity.rank, default=None)
