"""Check a running demo deployment from outside, as an agent and as a reviewer.

    python scripts/check_deployment.py http://127.0.0.1:8787

Reads SHIELD_CONSOLE_TOKEN and SHIELD_OPERATOR_TOKEN from the environment. The calls go through the
official MCP client over HTTP, so this tests the deployed gateway and not its Python code. It creates
one simulated refund and is meant for the demo configuration only.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from typing import Any

import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client


def reason(result: Any) -> str:
    """Why the gateway did not run a call, or an empty text if it ran."""
    if not result.is_error:
        return ""
    return str(json.loads(result.content[0].text)["mcp_shield"]["reason"])


async def refunds(web: httpx2.AsyncClient, headers: dict[str, str]) -> int:
    query = {"type": "tool_call.completed", "tool_ref": "finance/issue_refund"}
    return int((await web.get("/api/audit", params=query, headers=headers)).json()["total"])


async def check(base: str) -> list[str]:
    console = {"Authorization": f"Bearer {os.environ['SHIELD_CONSOLE_TOKEN']}"}
    agent = {"Authorization": f"Bearer {os.environ['SHIELD_OPERATOR_TOKEN']}"}
    refund = {"invoice_id": "INV-1003", "amount": 321, "reason": "Deployment check"}
    failed: list[str] = []

    def expect(name: str, seen: Any, wanted: Any) -> None:
        print(f"  [{'ok' if seen == wanted else 'FAILED'}] {name}: {seen}")
        if seen != wanted:
            failed.append(f"{name}: {seen!r} instead of {wanted!r}")

    async with (
        httpx2.AsyncClient(base_url=base) as web,
        httpx2.AsyncClient(headers=agent, timeout=30) as http,
        Client(streamable_http_client(f"{base}/mcp", http_client=http)) as mcp,
    ):
        expect("health check", (await web.get("/api/health")).json(), {"status": "ok"})
        expect("dashboard is served", "<title>MCP Shield" in (await web.get("/")).text, True)
        expect("API without a token", (await web.get("/api/overview")).status_code, 401)
        expect("API with an agent token", (await web.get("/api/overview", headers=agent)).status_code, 401)
        expect("MCP endpoint without a token", (await web.post("/mcp", json={})).status_code, 401)
        servers = (await web.get("/api/system", headers=console)).json()["servers"]
        expect("connected MCP servers", sum(1 for server in servers if server["connected"]), 4)

        names = {tool.name for tool in (await mcp.list_tools()).tools}
        expect("permitted tool is offered", "company__get_office" in names, True)
        expect("poisoned tool is hidden", "untrusted__convert_currency" in names, False)

        expect("permitted call", reason(await mcp.call_tool("company__get_office", {"city": "Berlin"})), "")
        record = await mcp.call_tool("company__get_employee_record", {"employee_id": "E-100"})
        expect("call on the denylist", reason(record), "policy_denied")
        poisoned = {"amount": 1, "base": "EUR", "quote": "USD"}
        blocked = await mcp.call_tool("untrusted__convert_currency", poisoned)
        expect("call to the poisoned tool", reason(blocked), "inspection_blocked")

        before = await refunds(web, console)
        held = await mcp.call_tool("finance__issue_refund", refund)
        expect("large refund", reason(held), "approval_required")
        path = f"/api/approvals/{json.loads(held.content[0].text)['mcp_shield']['approval_id']}/approve"
        expect("agent approves itself", (await web.post(path, json={}, headers=agent)).status_code, 401)
        expect("reviewer approves", (await web.post(path, json={}, headers=console)).status_code, 200)
        changed = await mcp.call_tool("finance__issue_refund", refund | {"amount": 322})
        expect("other amount after approval", reason(changed), "approval_required")
        expect("approved refund", reason(await mcp.call_tool("finance__issue_refund", refund)), "")
        again = await mcp.call_tool("finance__issue_refund", refund)
        expect("same refund again", reason(again) != "", True)

        expect("refunds executed according to the audit log", await refunds(web, console) - before, 1)
    return failed


def main() -> int:
    failed = asyncio.run(check(sys.argv[1].rstrip("/")))
    print("Failed: " + "; ".join(failed) if failed else "Deployment works.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
