from __future__ import annotations

import socket
from typing import Any

import pytest

from mcp_shield.gateway.validation import ArgumentsInvalidError, validate_arguments
from mcp_shield.hashing import call_fingerprint, canonical_json, tool_fingerprint
from tests.conftest import spec

SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {"n": {"type": "integer"}, "s": {"type": "string"}},
    "required": ["n"],
}


@pytest.mark.parametrize("arguments", [{"n": 1}, {"n": 1, "s": "x"}])
def test_valid(arguments: dict[str, Any]) -> None:
    validate_arguments(SCHEMA, arguments, 1000)


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        ({}, "required"),
        ({"n": "1"}, "type"),
        ({"n": True}, "type"),
        ({"n": 1, "extra": 1}, "undeclared"),
        ({"n": float("nan")}, "finite"),
        ({"n": 1, "s": "x" * 2000}, "larger"),
    ],
)
def test_invalid(arguments: dict[str, Any], message: str) -> None:
    with pytest.raises(ArgumentsInvalidError, match=message):
        validate_arguments(SCHEMA, arguments, 1000)


def test_free_form_arguments_need_an_explicit_schema() -> None:
    validate_arguments({"type": "object", "additionalProperties": True}, {"x": 1}, 1000)


def test_error_does_not_repeat_the_value() -> None:
    with pytest.raises(ArgumentsInvalidError) as caught:
        validate_arguments(SCHEMA, {"n": "my-secret"}, 1000)
    assert "my-secret" not in str(caught.value)


@pytest.mark.security
def test_remote_reference_is_never_fetched(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("the validator opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)
    schema = {"type": "object", "properties": {"x": {"$ref": "http://127.0.0.1:9/schema.json"}}}
    with pytest.raises(ArgumentsInvalidError, match="external"):
        validate_arguments(schema, {"x": 1}, 1000)


@pytest.mark.parametrize("schema", [{"type": "nonsense"}, {"$ref": "#"}])
def test_broken_schemas_are_refused(schema: dict[str, Any]) -> None:
    with pytest.raises(ArgumentsInvalidError):
        validate_arguments(schema, {"x": 1}, 1000)


def test_canonical_json_is_stable_and_strict() -> None:
    assert canonical_json({"b": 1, "a": [1, 2]}) == canonical_json({"a": [1, 2], "b": 1}) == '{"a":[1,2],"b":1}'
    with pytest.raises(ValueError, match="JSON"):
        canonical_json(float("inf"))


def test_fingerprint_depends_on_every_part_of_the_call() -> None:
    base: dict[str, Any] = {"client_id": "a", "role": "r", "tool": spec(), "arguments": {"city": "x"}}
    variants = [
        base,
        base | {"client_id": "b"},
        base | {"role": "s"},
        base | {"tool": spec("other")},
        base | {"tool": spec(description="changed")},
        base | {"arguments": {"city": "y"}},
        base | {"arguments": {"city": "x", "z": None}},
    ]
    assert len({call_fingerprint(**variant) for variant in variants}) == len(variants)
    assert call_fingerprint(**base) == call_fingerprint(**base)


def test_tool_fingerprint_covers_schema_and_annotations() -> None:
    prints = {
        tool_fingerprint(item)
        for item in (spec(), spec(title="t"), spec(annotations={"readOnlyHint": True}), spec(input_schema={}))
    }
    assert len(prints) == 4
