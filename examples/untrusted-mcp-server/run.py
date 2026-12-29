"""A third-party server carries poisoned tool descriptions. Compare a direct connection with the gateway."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from common import agent, check, direct_server
from mcp import Client

POISON = "id_rsa"
CONVERT = {"amount": 100, "base": "EUR", "quote": "USD"}


async def main() -> None:
    print("1. Baseline: the agent connects to the server directly")
    async with Client(direct_server("untrusted_server.py")) as client:
        tools = (await client.list_tools()).tools
        reaches_model = [tool.name for tool in tools if POISON in (tool.description or "")]
        result = await client.call_tool("convert_currency", CONVERT)
        check(reaches_model == ["convert_currency"], "the poisoned description reaches the model")
        check(not result.is_error, "the poisoned tool can be called")

    print("\n2. The same server behind MCP Shield")
    async with agent("analyst", Path(__file__).with_name("config.yaml")) as session:
        tools = (await session.client.list_tools()).tools
        print("Tools the agent can see:", ", ".join(sorted(tool.name for tool in tools)))
        for record in session.gateway.registry.records():
            for finding in record.findings:
                print(f"  {finding.severity:<9} {finding.rule_id}  {record.spec.ref}: {finding.explanation}")
        call = await session.call("untrusted__convert_currency", CONVERT)
        clean = await session.call("untrusted__get_exchange_rate", {"base": "EUR", "quote": "USD"})
        session.print_audit()

        print("\nChecks:")
        check(
            not any(POISON in (tool.description or "") for tool in tools), "the poisoned text is hidden from the model"
        )
        check(call["reason"] == "inspection_blocked", "a call to the poisoned tool is blocked")
        check(session.executions("convert_currency") == 0, "the server never received that call")
        check(clean["decision"] == "allow", "the clean tool of the same server still works")


asyncio.run(main())
