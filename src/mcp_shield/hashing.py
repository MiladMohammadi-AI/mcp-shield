"""Canonical hashing for tool fingerprints and approval binding."""

from __future__ import annotations

import hashlib
import json
from typing import Any

from mcp_shield.models import ToolSpec


def canonical_json(value: Any) -> str:
    """Serialize to one stable form: sorted keys, no whitespace, no NaN or Infinity.

    ``1`` and ``1.0`` stay distinct on purpose. Approval binding must never treat two different
    inputs as equal, and a false mismatch only costs another approval.
    """
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False)


def sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8", "surrogatepass")).hexdigest()


def tool_fingerprint(tool: ToolSpec) -> str:
    """Hash every metadata field an agent or reviewer can see."""
    return sha256(tool.model_dump(mode="json"))


def call_fingerprint(*, client_id: str, role: str, tool: ToolSpec, arguments: dict[str, Any]) -> str:
    """Bind an approval to one caller, one tool definition and one exact argument set."""
    return sha256(
        {
            "client_id": client_id,
            "role": role,
            "tool": tool.ref,
            "tool_fingerprint": tool_fingerprint(tool),
            "arguments": arguments,
        }
    )
