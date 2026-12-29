"""Argument validation against a tool's own JSON Schema.

Schemas come from untrusted servers, so the stock validator is changed in two ways. It gets an
empty reference registry, because the default would download remote ``$ref`` targets and let a
server make the gateway send requests to any address. And it works against a deadline, because
nested references and regular expressions can need exponential time.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Iterator
from contextvars import ContextVar
from typing import Any

import referencing
import referencing.exceptions
from jsonschema import Draft202012Validator, validators
from jsonschema.exceptions import SchemaError, ValidationError

from mcp_shield.hashing import canonical_json
from mcp_shield.patterns import Deadline, PatternError, matches

_MAX_SECONDS = 0.5
_deadline: ContextVar[Deadline] = ContextVar("validation_deadline")
_COMPOSING = ("$ref", "$dynamicRef", "allOf", "anyOf", "oneOf", "not", "if", "then", "else", "dependentSchemas")


class ArgumentsInvalidError(ValueError):
    pass


def _pattern(validator: Any, pattern: str, instance: Any, schema: Any) -> Iterator[ValidationError]:
    if isinstance(instance, str) and not matches(pattern, instance, _deadline.get()):
        yield ValidationError("does not match the pattern")


def _pattern_properties(validator: Any, value: Any, instance: Any, schema: Any) -> Iterator[ValidationError]:
    if isinstance(instance, dict):
        for pattern, subschema in value.items():
            for key, item in instance.items():
                if matches(pattern, key, _deadline.get()):
                    yield from validator.descend(item, subschema, path=key, schema_path=pattern)


def _additional_properties(validator: Any, value: Any, instance: Any, schema: Any) -> Iterator[ValidationError]:
    if not isinstance(instance, dict):
        return
    declared, patterns = schema.get("properties", {}), schema.get("patternProperties", {})
    for key, item in instance.items():
        if key in declared or any(matches(pattern, key, _deadline.get()) for pattern in patterns):
            continue
        if value is False:
            yield ValidationError("undeclared argument")
        elif isinstance(value, dict):
            yield from validator.descend(item, value, path=key)


def _timed(check: Callable[..., Any]) -> Callable[..., Iterator[ValidationError]]:
    def run(validator: Any, value: Any, instance: Any, schema: Any) -> Iterator[ValidationError]:
        _deadline.get().check()
        yield from check(validator, value, instance, schema) or ()

    return run


_Validator = validators.extend(  # type: ignore[no-untyped-call]
    Draft202012Validator,
    {
        name: _timed(check)
        for name, check in {
            **Draft202012Validator.VALIDATORS,
            "pattern": _pattern,
            "patternProperties": _pattern_properties,
            "additionalProperties": _additional_properties,
        }.items()
    },
)


def _without_dialect(value: Any) -> Any:
    """Drop ``$schema``. In a subschema it would switch to a stock validator without the deadline."""
    if isinstance(value, dict):
        return {
            key: _without_dialect(item)
            for key, item in value.items()
            if not (key == "$schema" and isinstance(item, str))
        }
    return [_without_dialect(item) for item in value] if isinstance(value, list) else value


def _uses(value: Any, keyword: str) -> bool:
    if isinstance(value, dict):
        return keyword in value or any(_uses(item, keyword) for item in value.values())
    return isinstance(value, list) and any(_uses(item, keyword) for item in value)


def _closed(schema: dict[str, Any]) -> dict[str, Any]:
    """Reject undeclared arguments unless the schema itself says what happens to them."""
    if "additionalProperties" in schema or "unevaluatedProperties" in schema:
        return schema
    if any(key in schema for key in _COMPOSING):
        return {**schema, "unevaluatedProperties": False}
    return {**schema, "additionalProperties": False}


def validate_arguments(schema: dict[str, Any], arguments: dict[str, Any], max_bytes: int) -> None:
    """Raise ArgumentsInvalidError unless the arguments fit the schema exactly.

    Arguments that the schema does not declare are rejected, also when the schema omits
    ``additionalProperties``. A server that really accepts free-form arguments must say so.
    """
    try:
        size = len(canonical_json(arguments).encode("utf-8", "surrogatepass"))
    except (ValueError, TypeError, RecursionError) as error:
        raise ArgumentsInvalidError("arguments are not plain finite JSON") from error
    if size > max_bytes:
        raise ArgumentsInvalidError(f"arguments are larger than {max_bytes} bytes")

    token = _deadline.set(Deadline(_MAX_SECONDS))
    try:
        Draft202012Validator.check_schema(schema)
        strict = _closed(_without_dialect(schema))
        if _uses(strict, "unevaluatedProperties") and _uses(strict, "patternProperties"):
            # The library matches these patterns without a time limit.
            raise ArgumentsInvalidError("the tool's input schema combines features that cannot be checked safely")
        validator = _Validator(strict, registry=referencing.Registry())
        problems = sorted(validator.iter_errors(arguments), key=lambda item: list(map(str, item.absolute_path)))
    except SchemaError as error:
        raise ArgumentsInvalidError("the tool's input schema is not valid") from error
    except PatternError as error:
        raise ArgumentsInvalidError(f"the tool's input schema cannot be checked: {error}") from error
    except referencing.exceptions.Unresolvable as error:
        raise ArgumentsInvalidError("the tool's input schema refers to an external document") from error
    except RecursionError as error:
        raise ArgumentsInvalidError("the tool's input schema is recursive without end") from error
    finally:
        _deadline.reset(token)
    if problems:
        if any(item.validator in ("additionalProperties", "unevaluatedProperties") for item in problems):
            declared = schema.get("properties")
            extra = sorted(set(arguments) - set(declared if isinstance(declared, dict) else ()))
            if extra:
                raise ArgumentsInvalidError(f"undeclared arguments: {json.dumps(extra)}")
        # The offending value is left out: the message is logged and shown, the value may be secret.
        first = problems[0]
        where = "/".join(str(part) for part in first.absolute_path) or "arguments"
        raise ArgumentsInvalidError(f"{where}: does not satisfy '{first.validator}'")
