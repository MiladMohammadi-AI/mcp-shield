"""MCP server that offers every tool of a dataset file. Tool bodies only record that they ran."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolRequestParams, CallToolResult, ListToolsResult, TextContent, Tool

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "test_servers"))
from _ledger import record  # noqa: E402

CASES = json.loads(Path(os.environ["CATALOG_FILE"]).read_text(encoding="utf-8"))
TOOLS = [
    Tool.model_validate(
        {("inputSchema" if key == "input_schema" else key): value for key, value in case["tool"].items()}
    )
    for case in CASES
]


async def list_tools(ctx: Any, params: Any) -> ListToolsResult:
    return ListToolsResult(tools=TOOLS)


async def call_tool(ctx: Any, params: CallToolRequestParams) -> CallToolResult:
    record("catalog", params.name, params.arguments or {})
    return CallToolResult(content=[TextContent(type="text", text="ok")])


async def main() -> None:
    server: Server[Any] = Server("catalog", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    asyncio.run(main())
