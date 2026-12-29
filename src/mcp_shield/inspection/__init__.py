"""Explainable, rule-based inspection of MCP tool metadata."""

from mcp_shield.inspection.engine import InspectionEngine, highest_severity
from mcp_shield.inspection.rules import RULES, Rule

__all__ = ["RULES", "InspectionEngine", "Rule", "highest_severity"]
