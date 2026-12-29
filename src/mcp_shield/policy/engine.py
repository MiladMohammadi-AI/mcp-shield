"""Policy evaluation.

Order of evaluation, each step final when it applies:

1. Unknown role: deny.
2. Denylist: deny.
3. Operation class not permitted for the role: deny.
4. Any matching ``deny`` rule: deny, wherever it stands in the file.
5. First matching ``allow`` or ``require_approval`` rule, own rules before inherited ones.
   ``allow`` on a sensitive tool is raised to ``require_approval``.
6. Nothing matched: deny.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from fnmatch import fnmatchcase
from typing import Any

from mcp_shield.models import Decision
from mcp_shield.patterns import Deadline, PatternError, matches
from mcp_shield.policy.models import ArgumentRule, Operation, Policy, PolicyDecision, PolicyRule

_MAX_PATTERN_INPUT = 4096
_MAX_SECONDS = 0.5


class Unclear(str):
    """A condition that could not be evaluated, for example because the value has another type.

    Permitting rules treat it as not met. Deny rules treat it as met, so neither fails open.
    """


def tool_matches(tool_ref: str, patterns: Iterable[str]) -> bool:
    server, _, name = tool_ref.partition("/")
    for pattern in patterns:
        if pattern == "*":
            return True
        pattern_server, _, pattern_name = pattern.partition("/")
        if fnmatchcase(server, pattern_server) and fnmatchcase(name, pattern_name):
            return True
    return False


def _same(left: Any, right: Any) -> bool:
    """Equality without Python's ``True == 1``."""
    return isinstance(left, bool) == isinstance(right, bool) and bool(left == right)


def check_argument(rule: ArgumentRule, present: bool, value: Any, deadline: Deadline | None = None) -> str | None:
    """Return why the argument fails the rule, or None when it passes."""
    if not present:
        return None if rule.optional else "argument is missing"
    if "equals" in rule.model_fields_set and not _same(value, rule.equals):
        return f"must equal {rule.equals!r}"
    if rule.one_of is not None and not any(_same(value, option) for option in rule.one_of):
        return f"must be one of {rule.one_of}"
    if rule.min is not None or rule.max is not None:
        if isinstance(value, bool) or not isinstance(value, int | float) or not math.isfinite(value):
            return Unclear("must be a finite number")
        if rule.min is not None and value < rule.min:
            return f"must be at least {rule.min:g}"
        if rule.max is not None and value > rule.max:
            return f"must be at most {rule.max:g}"
    if rule.max_length is not None:
        if not isinstance(value, str | list):
            return Unclear("must be text or a list")
        if len(value) > rule.max_length:
            return f"must have at most {rule.max_length} items"
    if rule.pattern is not None:
        if not isinstance(value, str) or len(value) > _MAX_PATTERN_INPUT:
            return Unclear("must be text of a supported length")
        try:
            if not matches(rule.pattern, value, deadline or Deadline(_MAX_SECONDS), full=True):
                return f"must match {rule.pattern}"
        except PatternError as error:
            return Unclear(str(error))
    return None


def _failures(rule: PolicyRule, arguments: dict[str, Any], deadline: Deadline) -> list[str]:
    failures = []
    for name, condition in rule.arguments.items():
        problem = check_argument(condition, name in arguments, arguments.get(name), deadline)
        if problem is None or (rule.effect is Decision.DENY and isinstance(problem, Unclear)):
            continue
        failures.append(f"{name}: {problem}")
    return failures


class PolicyEngine:
    def __init__(self, policy: Policy) -> None:
        self.policy = policy

    def operation(self, tool_ref: str) -> Operation:
        """Classify a tool. An exact entry wins; otherwise the strictest matching pattern applies."""
        exact = self.policy.operations.get(tool_ref)
        if exact is not None:
            return exact
        order = list(Operation)
        matches = [value for pattern, value in self.policy.operations.items() if tool_matches(tool_ref, [pattern])]
        return max(matches, key=order.index, default=Operation.SENSITIVE)

    def evaluate(self, role: str, tool_ref: str, arguments: dict[str, Any]) -> PolicyDecision:
        operation = self.operation(tool_ref)
        trace: list[dict[str, Any]] = []

        def result(decision: Decision, rule_id: str | None, explanation: str) -> PolicyDecision:
            return PolicyDecision(
                decision=decision, rule_id=rule_id, operation=operation, explanation=explanation, trace=trace
            )

        blocked = self._role_block(role, tool_ref, operation)
        if blocked is not None:
            return result(Decision.DENY, blocked[0], blocked[1])

        deadline = Deadline(_MAX_SECONDS)
        first: PolicyRule | None = None
        for rule in self.policy.effective_rules(role):
            if not tool_matches(tool_ref, rule.tools):
                continue
            failures = _failures(rule, arguments, deadline)
            trace.append({"rule": rule.id, "effect": rule.effect.value, "matched": not failures, "failures": failures})
            if failures:
                continue
            if rule.effect is Decision.DENY:
                return result(Decision.DENY, rule.id, rule.reason or f"Rule '{rule.id}' denies this call.")
            first = first or rule

        if first is None:
            detail = "; ".join(f"{item['rule']}: {', '.join(item['failures'])}" for item in trace)
            return result(
                Decision.DENY,
                None,
                f"No rule permits this call ({detail})." if detail else "No rule permits this tool for the role.",
            )
        if first.effect is Decision.ALLOW and operation is Operation.SENSITIVE:
            return result(
                Decision.REQUIRE_APPROVAL,
                first.id,
                "The tool is classified as sensitive, so a human must approve it.",
            )
        return result(first.effect, first.id, first.reason or f"Rule '{first.id}' applies.")

    def may_ever_call(self, role: str, tool_ref: str) -> bool:
        """Whether some arguments could be permitted. Discovery hides every other tool."""
        if self._role_block(role, tool_ref, self.operation(tool_ref)) is not None:
            return False
        rules = [rule for rule in self.policy.effective_rules(role) if tool_matches(tool_ref, rule.tools)]
        if any(rule.effect is Decision.DENY and not rule.arguments for rule in rules):
            return False
        return any(rule.effect is not Decision.DENY for rule in rules)

    def _role_block(self, role: str, tool_ref: str, operation: Operation) -> tuple[str | None, str] | None:
        definition = self.policy.roles.get(role)
        if definition is None:
            return None, f"Role '{role}' is not defined in the policy."
        if tool_matches(tool_ref, self.policy.denylist):
            return "denylist", "The tool is on the denylist."
        if operation not in definition.operations:
            return "operation-class", f"Role '{role}' may not use {operation.value} tools."
        return None
