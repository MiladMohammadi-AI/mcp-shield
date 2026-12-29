"""Shared fixtures. Lab servers are real MCP servers started over stdio; fakes replace them in unit tests."""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from mcp.types import CallToolResult, TextContent

from mcp_shield.config import ShieldConfig
from mcp_shield.gateway import ShieldGateway
from mcp_shield.gateway.upstream import UpstreamError
from mcp_shield.models import Identity, ToolSpec

ROOT = Path(__file__).resolve().parent.parent
LAB = ROOT / "test_servers"
POLICY = ROOT / "policies" / "default.yaml"

ANALYST = Identity(client_id="analyst-agent", role="analyst")
OPERATOR = Identity(client_id="operator-agent", role="operator")
ADMIN = Identity(client_id="admin-agent", role="administrator")


class Ledger:
    """Reads what the lab servers really executed."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def calls(self, tool: str | None = None) -> list[dict[str, Any]]:
        if not self.path.exists():
            return []
        rows = [json.loads(line) for line in self.path.read_text(encoding="utf-8").splitlines()]
        return [row for row in rows if tool in (None, row["tool"])]


@pytest.fixture
def ledger(tmp_path: Path) -> Ledger:
    return Ledger(tmp_path / "ledger.jsonl")


ConfigFactory = Callable[..., ShieldConfig]


@pytest.fixture
def make_config(tmp_path: Path, ledger: Ledger) -> ConfigFactory:
    def factory(*servers: str, **overrides: Any) -> ShieldConfig:
        env = {"LAB_LEDGER": str(ledger.path), "LAB_MUTATION_FILE": str(tmp_path / "mutate")}
        data: dict[str, Any] = {
            "version": 1,
            "database": tmp_path / "shield.db",
            "policy": POLICY,
            "servers": {
                name: {
                    "transport": "stdio",
                    "command": sys.executable,
                    "args": [str(LAB / f"{name}_server.py")],
                    "env": env,
                }
                for name in servers or ("company", "finance")
            },
            "clients": [
                {"id": "analyst-agent", "role": "analyst", "token_env": "T_ANALYST"},
                {"id": "operator-agent", "role": "operator", "token_env": "T_OPERATOR"},
                {"id": "admin-agent", "role": "administrator", "token_env": "T_ADMIN"},
            ],
            "console": [
                {"id": "viewer", "access": "viewer", "token_env": "T_VIEWER"},
                {"id": "reviewer", "access": "reviewer", "token_env": "T_REVIEWER"},
                {"id": "lead", "access": "admin", "token_env": "T_LEAD"},
            ],
        }
        return ShieldConfig.model_validate(data | overrides)

    return factory


def spec(name: str = "get_office", server: str = "company", **fields: Any) -> ToolSpec:
    defaults: dict[str, Any] = {
        "description": "Return an office address.",
        "input_schema": {"type": "object", "properties": {"city": {"type": "string"}}, "required": ["city"]},
    }
    return ToolSpec(server=server, name=name, **(defaults | fields))


class FakeUpstream:
    """In-memory stand-in for UpstreamConnection that counts executions."""

    protocol_version = "test"
    last_error: str | None = None

    def __init__(self, tools: list[ToolSpec]) -> None:
        self.tools = tools
        self.calls: list[tuple[str, dict[str, Any]]] = []
        self.connected = True
        self.fail_listing = False
        self.call_error: Exception | None = None
        self.is_error = False

    async def list_tools(self) -> list[ToolSpec]:
        if self.fail_listing:
            raise UpstreamError("offline")
        return list(self.tools)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> CallToolResult:
        self.calls.append((name, arguments))
        if self.call_error:
            raise self.call_error
        return CallToolResult(content=[TextContent(type="text", text="done")], is_error=self.is_error)

    async def close(self) -> None:
        self.connected = False


REFUND = spec(
    "issue_refund",
    "finance",
    description="Issue a simulated refund.",
    input_schema={
        "type": "object",
        "properties": {
            "invoice_id": {"type": "string"},
            "amount": {"type": "number"},
            "reason": {"type": "string"},
        },
        "required": ["invoice_id", "amount", "reason"],
    },
)


@pytest.fixture
def fake_gateway(make_config: ConfigFactory) -> Callable[..., tuple[ShieldGateway, dict[str, FakeUpstream]]]:
    """Build a gateway whose servers are fakes. Enter it with ``async with`` before use."""

    def factory(
        tools: dict[str, list[ToolSpec]] | None = None, **overrides: Any
    ) -> tuple[ShieldGateway, dict[str, FakeUpstream]]:
        tools = tools or {"company": [spec()], "finance": [REFUND]}
        gateway = ShieldGateway(make_config(*tools, **overrides))
        fakes = {name: FakeUpstream(items) for name, items in tools.items()}
        gateway.connections.update(fakes)  # type: ignore[arg-type]
        return gateway, fakes

    return factory


@pytest.fixture
def tokens(monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    values = {
        name: f"test-token-{name}-0123456789" for name in ("ANALYST", "OPERATOR", "ADMIN", "VIEWER", "REVIEWER", "LEAD")
    }
    for name, value in values.items():
        monkeypatch.setenv(f"T_{name}", value)
    return values


def child_environment() -> dict[str, str]:
    """Environment for subprocesses, with coverage hooks passed through when active."""
    return dict(os.environ)
