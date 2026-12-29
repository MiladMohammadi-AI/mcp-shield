"""Strict YAML loading. A duplicate key would silently drop a security rule, so it is an error."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

import yaml


class ConfigurationError(ValueError):
    """The configuration or policy cannot be used. The gateway does not start without a valid one."""


class _StrictLoader(yaml.SafeLoader):
    def construct_mapping(self, node: yaml.MappingNode, deep: bool = False) -> dict[Hashable, Any]:
        seen: set[Any] = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=True)
            if key in seen:
                raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


def load_yaml_mapping(text: str, source: str) -> dict[str, Any]:
    try:
        data = yaml.load(text, Loader=_StrictLoader)  # noqa: S506 - subclass of SafeLoader
    except (yaml.YAMLError, TypeError) as error:
        raise ConfigurationError(f"{source}: {error}") from error
    except RecursionError as error:
        raise ConfigurationError(f"{source}: nested too deeply") from error
    if not isinstance(data, dict):
        raise ConfigurationError(f"{source}: expected a mapping at the top level")
    return data
