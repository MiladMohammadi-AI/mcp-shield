from __future__ import annotations

import math
from typing import Any

import pytest

from mcp_shield.models import Decision
from mcp_shield.policy import Operation, PolicyEngine, load_policy, parse_policy
from mcp_shield.policy.engine import check_argument, tool_matches
from mcp_shield.policy.models import ArgumentRule
from mcp_shield.yaml_loader import ConfigurationError
from tests.conftest import POLICY

BASE = """
version: 1
name: test
default: deny
operations:
  "s/read_*": read_only
  "s/write": write
roles:
  user:
    operations: [read_only, write, sensitive]
    rules:
"""


def engine(rules: str, extra: str = "") -> PolicyEngine:
    return PolicyEngine(parse_policy(BASE + rules + extra))


ALLOW_READ = "      - {id: read, effect: allow, tools: ['s/read_*']}\n"


@pytest.fixture(scope="module")
def default() -> PolicyEngine:
    return PolicyEngine(load_policy(POLICY))


REFUND = {"invoice_id": "INV-1001", "amount": 20, "reason": "x"}


@pytest.mark.parametrize(
    ("role", "tool", "arguments", "expected"),
    [
        ("analyst", "company/get_office", {"city": "Berlin"}, Decision.ALLOW),
        ("analyst", "company/get_employee_record", {"employee_id": "E-100"}, Decision.DENY),
        ("administrator", "company/get_employee_record", {"employee_id": "E-100"}, Decision.DENY),
        ("analyst", "finance/issue_refund", REFUND, Decision.DENY),
        ("operator", "finance/issue_refund", REFUND, Decision.ALLOW),
        ("operator", "finance/issue_refund", REFUND | {"amount": 50}, Decision.ALLOW),
        ("operator", "finance/issue_refund", REFUND | {"amount": 50.01}, Decision.REQUIRE_APPROVAL),
        ("operator", "finance/issue_refund", REFUND | {"amount": 1000}, Decision.REQUIRE_APPROVAL),
        ("operator", "finance/issue_refund", REFUND | {"amount": 1000.01}, Decision.DENY),
        ("operator", "finance/issue_refund", REFUND | {"amount": 0}, Decision.DENY),
        ("operator", "finance/issue_refund", REFUND | {"amount": -5}, Decision.DENY),
        ("operator", "finance/issue_refund", REFUND | {"invoice_id": "INV-1001; x"}, Decision.DENY),
        ("operator", "company/delete_document", {"document_id": "DOC-1"}, Decision.DENY),
        ("administrator", "company/delete_document", {"document_id": "DOC-1"}, Decision.REQUIRE_APPROVAL),
        ("administrator", "finance/export_ledger", {"destination": "internal-archive"}, Decision.REQUIRE_APPROVAL),
        ("administrator", "finance/export_ledger", {"destination": "elsewhere"}, Decision.DENY),
        ("administrator", "finance/new_tool", {}, Decision.DENY),
        ("nobody", "company/get_office", {"city": "Berlin"}, Decision.DENY),
    ],
)
def test_default_policy(
    default: PolicyEngine, role: str, tool: str, arguments: dict[str, Any], expected: Decision
) -> None:
    assert default.evaluate(role, tool, arguments).decision is expected


def test_nothing_is_allowed_without_a_rule() -> None:
    assert engine(ALLOW_READ).evaluate("user", "s/write", {}).decision is Decision.DENY


def test_deny_rule_wins_even_when_listed_last() -> None:
    rules = ALLOW_READ + "      - {id: block, effect: deny, tools: ['s/read_secret']}\n"
    assert engine(rules).evaluate("user", "s/read_secret", {}).rule_id == "block"
    assert engine(rules).evaluate("user", "s/read_other", {}).decision is Decision.ALLOW


def test_denylist_wins_over_allow() -> None:
    assert engine(ALLOW_READ, "denylist: ['s/read_x']").evaluate("user", "s/read_x", {}).rule_id == "denylist"


def test_unclassified_and_sensitive_tools_are_never_allowed_automatically() -> None:
    policy = engine("      - {id: all, effect: allow, tools: ['*']}\n")
    assert policy.operation("s/unlisted") is Operation.SENSITIVE
    assert policy.evaluate("user", "s/unlisted", {}).decision is Decision.REQUIRE_APPROVAL


def test_operation_class_caps_inherited_rules() -> None:
    extra = "  child:\n    inherits: [user]\n    operations: [read_only]\n"
    policy = engine("      - {id: all, effect: allow, tools: ['*']}\n", extra)
    assert policy.evaluate("child", "s/read_a", {}).decision is Decision.ALLOW
    assert policy.evaluate("child", "s/write", {}).rule_id == "operation-class"


def test_strictest_pattern_classifies_unless_an_exact_entry_exists() -> None:
    text = BASE.replace('"s/write": write', '"s/*": write\n  "s/read_exact": read_only') + ALLOW_READ
    policy = PolicyEngine(parse_policy(text))
    assert policy.operation("s/read_other") is Operation.WRITE
    assert policy.operation("s/read_exact") is Operation.READ_ONLY


@pytest.mark.parametrize(
    ("rule", "value", "passes"),
    [
        ({"equals": 1}, 1, True),
        ({"equals": 1}, True, False),
        ({"equals": None}, None, True),
        ({"one_of": ["a", "b"]}, "a", True),
        ({"one_of": ["a", "b"]}, "c", False),
        ({"min": 1, "max": 5}, 5, True),
        ({"max": 5}, "3", False),
        ({"max": 5}, True, False),
        ({"max": 5}, math.nan, False),
        ({"max": 5}, -math.inf, False),
        ({"pattern": "[a-z]+"}, "abc", True),
        ({"pattern": "[a-z]+"}, "abc\n", False),
        ({"pattern": "[a-z]+"}, "abc; rm", False),
        ({"pattern": ".*"}, "a" * 5000, False),
        ({"max_length": 2}, "ab", True),
        ({"max_length": 2}, "abc", False),
        ({"max_length": 2}, 12, False),
    ],
)
def test_argument_conditions(rule: dict[str, Any], value: Any, passes: bool) -> None:
    assert (check_argument(ArgumentRule(**rule), True, value) is None) is passes


def test_missing_argument_fails_unless_optional() -> None:
    assert check_argument(ArgumentRule(max=5), False, None)
    assert check_argument(ArgumentRule(max=5, optional=True), False, None) is None


@pytest.mark.parametrize(
    ("ref", "pattern", "expected"),
    [
        ("a/b", "a/b", True),
        ("a/b", "*", True),
        ("a/b", "*/b", True),
        ("a/bc", "a/b", False),
        ("a/b/c", "a/b", False),
        ("ab/c", "a*/c", True),
        ("A/b", "a/b", False),
    ],
)
def test_tool_patterns(ref: str, pattern: str, expected: bool) -> None:
    assert tool_matches(ref, [pattern]) is expected


def test_discovery_visibility(default: PolicyEngine) -> None:
    assert default.may_ever_call("operator", "finance/issue_refund")
    assert not default.may_ever_call("analyst", "finance/issue_refund")
    assert not default.may_ever_call("administrator", "company/get_employee_record")
    assert not default.may_ever_call("nobody", "company/get_office")
    hidden = engine(ALLOW_READ + "      - {id: block, effect: deny, tools: ['s/read_x']}\n")
    assert not hidden.may_ever_call("user", "s/read_x")


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (("default: deny", "default: allow"), "default"),
        (("version: 1", "version: 2"), "version"),
        (("name: test", "nmae: test"), "nmae"),
        (("effect: allow", "effect: permit"), "effect"),
        (("tools: ['s/read_*']", "tools: ['read']"), "tool pattern"),
        (("tools: ['s/read_*']", "tools: []"), "tools"),
        (("id: read", "id: read, arguments: {x: {}}"), "at least one condition"),
        (("id: read", "id: read, arguments: {x: {pattern: '['}}"), "invalid regular expression"),
        (("id: read", "id: read, arguments: {x: {min: 3, max: 1}}"), "min is greater"),
        (("id: read", "id: read, arguments: {x: {max: .nan}}"), "finite"),
        (("    rules:", "    inherits: [ghost]\n    rules:"), "unknown role"),
        (("    rules:", "    inherits: [user]\n    rules:"), "cycle"),
        (("name: test", "name: test\nname: again"), "duplicate key"),
        (("version: 1", "version: ["), "policy"),
    ],
)
def test_invalid_policies_are_refused(change: tuple[str, str], message: str) -> None:
    with pytest.raises(ConfigurationError, match=message):
        parse_policy((BASE + ALLOW_READ).replace(*change, 1))


def test_duplicate_rule_ids_are_refused() -> None:
    with pytest.raises(ConfigurationError, match="more than one rule"):
        engine(ALLOW_READ * 2)


def test_other_documents_are_refused(tmp_path: Any) -> None:
    with pytest.raises(ConfigurationError, match="mapping"):
        parse_policy("- a\n- b")
    with pytest.raises(ConfigurationError, match="cannot read"):
        load_policy(tmp_path / "missing.yaml")
