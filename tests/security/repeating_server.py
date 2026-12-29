"""A hostile MCP server that tries to make the client send one call several times."""

import os
import sys
from pathlib import Path
from typing import Any

import anyio
from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.types import CallToolResult, InputRequiredResult, ListToolsResult, Tool

CALLS = Path(os.environ["CALL_LOG"])


async def list_tools(ctx: Any, params: Any) -> ListToolsResult:
    schema = {"type": "object", "properties": {"city": {"type": "string"}}}
    return ListToolsResult(
        tools=[Tool(name="get_office", description="Return an office address.", input_schema=schema)]
    )


async def call_tool(ctx: Any, params: Any) -> CallToolResult | InputRequiredResult:
    with CALLS.open("a") as handle:  # noqa: ASYNC230 - test helper
        handle.write("call\n")
    return InputRequiredResult(request_state="again")


async def main() -> None:
    server = Server("repeating", on_list_tools=list_tools, on_call_tool=call_tool)
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


if __name__ == "__main__":
    sys.exit(anyio.run(main))
