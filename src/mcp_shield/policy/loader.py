"""Loads and validates policy files."""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationError

from mcp_shield.policy.models import Policy
from mcp_shield.yaml_loader import ConfigurationError, load_yaml_mapping


def describe_errors(error: ValidationError) -> list[str]:
    return [
        f"{'.'.join(str(part) for part in item['loc']) or 'document'}: {item['msg']}"
        for item in error.errors()
    ]


def parse_policy(text: str, source: str = "policy") -> Policy:
    data = load_yaml_mapping(text, source)
    try:
        return Policy.model_validate(data)
    except ValidationError as error:
        raise ConfigurationError(f"{source}: " + "; ".join(describe_errors(error))) from error


def load_policy(path: Path) -> Policy:
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise ConfigurationError(f"cannot read policy {path}: {error}") from error
    return parse_policy(text, str(path))
