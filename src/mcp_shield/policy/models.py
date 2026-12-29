"""Typed policy document. Unknown keys and contradictory rules are errors, never warnings."""

from __future__ import annotations

import re
from enum import StrEnum
from typing import Any, Literal, Self

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictFloat,
    StrictInt,
    StrictStr,
    field_validator,
    model_validator,
)

from mcp_shield.models import Decision
from mcp_shield.patterns import compile_pattern

# "company/get_office", "company/get_*", "*/list_*", "*"
_TOOL_PATTERN = re.compile(r"^(?:\*|[A-Za-z0-9_.*-]+/[A-Za-z0-9_.*/-]+)$")
Scalar = StrictStr | StrictBool | StrictInt | StrictFloat
"""Strict, because a loose type would read ``true`` as ``1`` and the rule would never match."""


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Operation(StrEnum):
    READ_ONLY = "read_only"
    WRITE = "write"
    SENSITIVE = "sensitive"


def _check_patterns(values: list[str]) -> list[str]:
    for value in values:
        if not _TOOL_PATTERN.match(value):
            raise ValueError(f"'{value}' is not a tool pattern; use 'server/tool', 'server/get_*' or '*'")
    return values


class ArgumentRule(Strict):
    """A condition on one top-level argument. Every stated condition must hold."""

    equals: Scalar | None = None
    one_of: list[Scalar] | None = Field(default=None, min_length=1)
    pattern: str | None = None
    min: float | None = None
    max: float | None = None
    max_length: int | None = Field(default=None, ge=0)
    optional: bool = False
    """When false, a call that omits the argument does not satisfy the rule."""

    @field_validator("pattern")
    @classmethod
    def _compiles(cls, value: str | None) -> str | None:
        if value is not None:
            compile_pattern(value)
        return value

    @model_validator(mode="after")
    def _has_condition(self) -> Self:
        if self.model_fields_set <= {"optional"}:
            raise ValueError("an argument rule needs at least one condition")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min is greater than max")
        return self


class PolicyRule(Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$")
    effect: Decision
    tools: list[str] = Field(min_length=1)
    arguments: dict[str, ArgumentRule] = Field(default_factory=dict)
    reason: str = ""

    _patterns = field_validator("tools")(_check_patterns)


class Role(Strict):
    description: str = ""
    inherits: list[str] = Field(default_factory=list)
    operations: list[Operation] = Field(min_length=1)
    """Operation classes this role may use at all. This caps every rule, including inherited ones."""
    rules: list[PolicyRule] = Field(default_factory=list)


class Policy(Strict):
    version: Literal[1]
    name: str
    default: Literal["deny"]
    """Only ``deny`` is accepted. The field is required so that the file states it."""
    operations: dict[str, Operation] = Field(default_factory=dict)
    """Tool pattern to operation class. An unclassified tool counts as ``sensitive``."""
    denylist: list[str] = Field(default_factory=list)
    roles: dict[str, Role] = Field(min_length=1, max_length=100)

    _patterns = field_validator("denylist")(_check_patterns)

    @field_validator("operations")
    @classmethod
    def _operation_patterns(cls, value: dict[str, Operation]) -> dict[str, Operation]:
        _check_patterns(list(value))
        return value

    @model_validator(mode="after")
    def _references(self) -> Self:
        self._reject_cycles()
        for name, role in self.roles.items():
            for parent in role.inherits:
                if parent not in self.roles:
                    raise ValueError(f"role '{name}' inherits unknown role '{parent}'")
            seen: set[str] = set()
            for rule in self.effective_rules(name):
                if rule.id in seen:
                    raise ValueError(f"role '{name}' has more than one rule with id '{rule.id}'")
                seen.add(rule.id)
        return self

    def _reject_cycles(self) -> None:
        finished: set[str] = set()

        def visit(name: str, path: tuple[str, ...]) -> None:
            if name in path:
                raise ValueError(f"role inheritance cycle: {' -> '.join((*path, name))}")
            if name not in finished and name in self.roles:
                for parent in self.roles[name].inherits:
                    visit(parent, (*path, name))
                finished.add(name)

        for name in self.roles:
            visit(name, ())

    def _ancestry(self, name: str) -> list[str]:
        """Role names in evaluation order, own role first. Each role appears once."""
        order: dict[str, None] = {}

        def visit(role: str) -> None:
            if role not in order:
                order[role] = None
                for parent in self.roles[role].inherits:
                    visit(parent)

        visit(name)
        return list(order)

    def effective_rules(self, role: str) -> list[PolicyRule]:
        return [rule for name in self._ancestry(role) for rule in self.roles[name].rules]


class PolicyDecision(BaseModel):
    model_config = ConfigDict(frozen=True)

    decision: Decision
    rule_id: str | None
    operation: Operation
    explanation: str
    trace: list[dict[str, Any]] = Field(default_factory=list)
    """One entry per rule that names the tool, with the reason it did or did not apply."""
