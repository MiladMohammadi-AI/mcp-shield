"""Argument validation against a tool's own JSON Schema.

Schemas come from untrusted servers. The validator therefore gets an empty reference registry:
the library's default would download remote ``$ref`` targets, which would let a server make the
gateway send requests to any address.
"""

from __future__ import annotations

import json
from typing import Any

import referencing
import referencing.exceptions
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError

from mcp_shield.hashing import canonical_json


class ArgumentsInvalidError(ValueError):
    pass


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

    properties = schema.get("properties")
    declared = set(properties) if isinstance(properties, dict) else set()
    composed = any(key in schema for key in ("$ref", "allOf", "anyOf", "oneOf", "patternProperties"))
    if "additionalProperties" not in schema and not composed:
        extra = sorted(set(arguments) - declared)
        if extra:
            raise ArgumentsInvalidError(f"undeclared arguments: {json.dumps(extra)}")
    try:
        Draft202012Validator.check_schema(schema)
        validator = Draft202012Validator(schema, registry=referencing.Registry())
        problems = sorted(validator.iter_errors(arguments), key=lambda item: list(map(str, item.absolute_path)))
    except SchemaError as error:
        raise ArgumentsInvalidError("the tool's input schema is not valid") from error
    except referencing.exceptions.Unresolvable as error:
        raise ArgumentsInvalidError("the tool's input schema refers to an external document") from error
    except RecursionError as error:
        raise ArgumentsInvalidError("the tool's input schema is recursive without end") from error
    if problems:
        # The offending value is left out: the message is logged and shown, the value may be secret.
        first = problems[0]
        where = "/".join(str(part) for part in first.absolute_path) or "arguments"
        raise ArgumentsInvalidError(f"{where}: does not satisfy '{first.validator}'")
