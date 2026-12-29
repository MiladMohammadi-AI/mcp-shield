"""Interoperability: official SDK clients against the gateway, with real lab servers behind it."""

from __future__ import annotations

import json
import sys
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import httpx2
import pytest
import uvicorn
import yaml
from mcp import Client, StdioServerParameters
from mcp.client.streamable_http import streamable_http_client

from mcp_shield.api import create_app
from mcp_shield.gateway import ShieldGateway
from mcp_shield.gateway.server import APPROVAL_META_KEY, build_server
from mcp_shield.models import Execution, ReasonCode
from tests.conftest import ANALYST, OPERATOR, ConfigFactory, Ledger, child_environment

pytestmark = pytest.mark.slow

LARGE = {"invoice_id": "INV-1002", "amount": 400, "reason": "outage"}


def shield(result: Any) -> dict[str, Any]:
    assert result.is_error
    body: dict[str, Any] = json.loads(result.content[0].text)["mcp_shield"]
    assert result.structured_content == {"mcp_shield": body}
    return body


@pytest.mark.parametrize("mode", ["auto", "legacy"])
async def test_client_through_gateway_to_real_servers(make_config: ConfigFactory, ledger: Ledger, mode: Any) -> None:
    async with (
        ShieldGateway(make_config()) as gateway,
        Client(build_server(gateway, lambda _: OPERATOR), mode=mode) as client,
    ):
        names = {tool.name for tool in (await client.list_tools()).tools}
        assert {"company__get_office", "finance__issue_refund"} <= names
        assert not {"company__get_employee_record", "company__delete_document"} & names

        office = await client.call_tool("company__get_office", {"city": "Berlin"})
        assert not office.is_error
        assert office.structured_content["address"] == "Musterstrasse 1, Berlin"

        assert shield(await client.call_tool("company__get_employee_record", {"employee_id": "E-100"}))["reason"] == (
            "policy_denied"
        )
        held = shield(await client.call_tool("finance__issue_refund", LARGE))
        assert held["reason"] == "approval_required"
        assert ledger.calls("issue_refund") == []

        gateway.approvals.decide(held["approval_id"], reviewer="lead", approve=True)
        meta: Any = {APPROVAL_META_KEY: held["approval_id"]}
        assert not (await client.call_tool("finance__issue_refund", LARGE, meta=meta)).is_error
        assert shield(await client.call_tool("finance__issue_refund", LARGE, meta=meta))["reason"] == (
            "approval_already_used"
        )
        assert len(ledger.calls("issue_refund")) == 1
        assert ledger.calls("get_employee_record") == []


async def test_real_server_that_changes_its_description(
    make_config: ConfigFactory, ledger: Ledger, tmp_path: Path
) -> None:
    async with ShieldGateway(make_config("notes")) as gateway:
        assert (await gateway.call_tool(ANALYST, "notes__list_notes", {})).execution is Execution.SUCCEEDED
        (tmp_path / "mutate").touch()
        assert (await gateway.call_tool(ANALYST, "notes__list_notes", {})).reason is ReasonCode.METADATA_CHANGED
        assert await gateway.visible_tools(ANALYST) == []
        assert len(ledger.calls()) == 1


async def test_crashed_server_is_restarted_for_the_next_call(make_config: ConfigFactory, tmp_path: Path) -> None:
    script = tmp_path / "crash_server.py"
    script.write_text(
        "import os\n"
        "from mcp.server.mcpserver import MCPServer\n"
        "s = MCPServer('company')\n"
        "@s.tool()\n"
        "def get_office(city: str) -> str:\n"
        "    if city == 'crash':\n"
        "        os._exit(1)\n"
        "    return city\n"
        "s.run('stdio')\n",
        encoding="utf-8",
    )
    server = {"transport": "stdio", "command": sys.executable, "args": [str(script)]}
    async with ShieldGateway(make_config(servers={"company": server})) as gateway:
        crashed = await gateway.call_tool(ANALYST, "company__get_office", {"city": "crash"})
        assert (crashed.reason, crashed.execution) == (ReasonCode.UPSTREAM_ERROR, Execution.UNKNOWN)
        again = await gateway.call_tool(ANALYST, "company__get_office", {"city": "x"})
        assert again.execution is Execution.SUCCEEDED


async def test_server_that_cannot_start(make_config: ConfigFactory) -> None:
    broken = {"transport": "stdio", "command": sys.executable, "args": ["-c", "raise SystemExit(3)"]}
    async with ShieldGateway(make_config(servers={"company": broken})) as gateway:
        assert gateway.registry.records() == []
        assert not gateway.connections["company"].connected
        outcome = await gateway.call_tool(ANALYST, "company__get_office", {"city": "x"})
        assert outcome.reason is ReasonCode.UNKNOWN_TOOL


async def test_stdio_process(make_config: ConfigFactory, tmp_path: Path, ledger: Ledger) -> None:
    config = tmp_path / "config.yaml"
    config.write_text(yaml.safe_dump(make_config("company").model_dump(mode="json", exclude_none=True)), "utf-8")
    command = StdioServerParameters(
        command=sys.executable,
        args=["-m", "mcp_shield", "stdio", "-c", str(config), "--client", "analyst-agent"],
        env=child_environment(),
    )
    async with Client(command) as client:
        assert client.server_info is not None
        assert client.server_info.name == "mcp-shield"
        assert len((await client.list_tools()).tools) == 4
        assert not (await client.call_tool("company__get_office", {"city": "vienna"})).is_error
        denied = await client.call_tool("company__get_employee_record", {"employee_id": "E-100"})
        assert shield(denied)["reason"] == "policy_denied"
    assert [call["tool"] for call in ledger.calls()] == ["get_office"]


@pytest.fixture
def live_server(make_config: ConfigFactory, tokens: dict[str, str]) -> Iterator[str]:
    server = uvicorn.Server(uvicorn.Config(create_app(make_config("company", "finance")), port=0, log_level="error"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    deadline = time.time() + 30
    while not server.started and time.time() < deadline:
        time.sleep(0.02)
    port = server.servers[0].sockets[0].getsockname()[1]
    yield f"http://127.0.0.1:{port}"
    server.should_exit = True
    thread.join(20)


async def test_streamable_http_with_tokens(live_server: str, tokens: dict[str, str], ledger: Ledger) -> None:
    async def tools(token: str) -> set[str]:
        headers = {"Authorization": f"Bearer {token}"}
        async with (
            httpx2.AsyncClient(headers=headers) as http,
            Client(streamable_http_client(f"{live_server}/mcp", http_client=http)) as client,
        ):
            await client.call_tool("company__get_office", {"city": "berlin"})
            return {tool.name for tool in (await client.list_tools()).tools}

    assert "finance__issue_refund" in await tools(tokens["OPERATOR"])
    assert "finance__issue_refund" not in await tools(tokens["ANALYST"])
    assert len(ledger.calls("get_office")) == 2

    body = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    async with httpx.AsyncClient() as http:
        for headers in (
            {},
            {"Authorization": "Bearer wrong-token-0123456789"},
            {"Authorization": tokens["OPERATOR"]},
            {"Authorization": f"Bearer {tokens['LEAD']}"},
        ):
            response = await http.post(f"{live_server}/mcp", json=body, headers=headers)
            assert response.status_code == 401
        rebound = await http.post(
            f"{live_server}/mcp",
            json=body,
            headers={"Host": "attacker.example", "Authorization": f"Bearer {tokens['OPERATOR']}"},
        )
        assert rebound.status_code in (400, 403, 421)
