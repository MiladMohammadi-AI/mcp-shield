"""Shared set-up of the examples: a real MCP client, the gateway and local lab servers."""

from __future__ import annotations

import json
import os
import sys
import tempfile
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mcp import Client, StdioServerParameters

from mcp_shield.audit import AuditFilter
from mcp_shield.config import load_config
from mcp_shield.gateway import ShieldGateway
from mcp_shield.gateway.server import build_server
from mcp_shield.models import Identity

ROOT = Path(__file__).resolve().parent.parent


@dataclass
class Session:
    """What an example can see: the agent's MCP client, and the operator's view of the gateway."""

    client: Client
    gateway: ShieldGateway
    ledger: Path

    async def call(self, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        """Call a tool as the agent would, print the answer and return it."""
        print(f"\n> {tool} {json.dumps(arguments)}")
        result = await self.client.call_tool(tool, arguments)
        text = result.content[0].text if result.content else ""  # type: ignore[union-attr]
        body = json.loads(text) if text.startswith("{") else {"text": text}
        shield = body.get("mcp_shield")
        if result.is_error and shield:
            print(f"  {shield['decision'].upper()}  {shield['reason']}: {shield['message']}")
            return dict(shield)
        print(f"  EXECUTED  {json.dumps(body)}")
        return {"decision": "allow", "result": body}

    def executions(self, tool: str) -> int:
        """How often the server really ran a tool, according to the server itself."""
        if not self.ledger.exists():
            return 0
        lines = self.ledger.read_text(encoding="utf-8").splitlines()
        return sum(1 for line in lines if json.loads(line)["tool"] == tool)

    def print_audit(self) -> None:
        print("\nAudit log, oldest first:")
        events, _ = self.gateway.audit.search(AuditFilter(), limit=200)
        for event in reversed(events):
            if event.tool_ref:
                detail = event.reason or event.actor or event.severity or ""
                print(f"  {event.type:<22} {event.tool_ref:<34} {event.decision or '':<17} {detail}")


@asynccontextmanager
async def agent(role: str, config_file: Path) -> AsyncIterator[Session]:
    """Connect an SDK client as the given role. State is temporary, so every run starts clean."""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory:
        ledger = Path(directory) / "ledger.jsonl"
        os.environ["LAB_LEDGER"] = str(ledger)  # referenced by the example configurations
        config = load_config(config_file).model_copy(update={"database": Path(directory) / "example.db"})
        identity = Identity(client_id=f"{role}-agent", role=role)
        async with (
            ShieldGateway(config) as gateway,
            Client(build_server(gateway, lambda _: identity)) as client,
        ):
            yield Session(client, gateway, ledger)


def direct_server(script: str) -> StdioServerParameters:
    """Parameters for a connection without the gateway, used as a baseline."""
    return StdioServerParameters(command=sys.executable, args=[str(ROOT / "test_servers" / script)])


def check(condition: bool, claim: str) -> None:
    """Verify a claim of the example. The process exits with an error when it does not hold."""
    print(f"  [{'ok' if condition else 'FAILED'}] {claim}")
    if not condition:
        raise SystemExit(1)
