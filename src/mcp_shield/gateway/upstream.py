"""Connections to upstream MCP servers through the official SDK client."""

from __future__ import annotations

import asyncio
import logging
from typing import Any

from mcp import Client, ConnectionClosedError, StdioServerParameters
from mcp.types import CallToolResult

from mcp_shield.config import HttpServer, LimitsConfig, StdioServer
from mcp_shield.models import ToolSpec

logger = logging.getLogger(__name__)

_MAX_PAGES = 50
_MAX_TOOLS = 1000
_MAX_LIST_CHARACTERS = 1_000_000


class UpstreamError(Exception):
    """The upstream server cannot be used right now. Nothing was executed."""


class UpstreamResultUnknownError(Exception):
    """A call was sent but its result is unknown. It must not be repeated automatically."""


class UpstreamConnection:
    """Owns one SDK client.

    The client is opened and closed inside a single task, because its cancel scopes may not cross
    tasks. No sampling, elicitation or roots callback is registered, so an upstream server cannot
    ask the agent's model for anything through the gateway.
    """

    def __init__(self, server_id: str, config: StdioServer | HttpServer, limits: LimitsConfig) -> None:
        self.server_id = server_id
        self.config = config
        self.limits = limits
        self.last_error: str | None = None
        self._client: Client | None = None
        self._owner: asyncio.Task[None] | None = None
        self._stop = asyncio.Event()
        self._lock = asyncio.Lock()

    @property
    def connected(self) -> bool:
        return self._client is not None

    @property
    def protocol_version(self) -> str | None:
        return self._client.protocol_version if self._client else None

    async def _own(self, ready: asyncio.Future[None], stop: asyncio.Event) -> None:
        target = (
            StdioServerParameters(
                command=self.config.command, args=self.config.args, env=self.config.env, cwd=self.config.cwd
            )
            if isinstance(self.config, StdioServer)
            else self.config.url
        )
        try:
            async with Client(
                target,
                read_timeout_seconds=self.limits.call_timeout_seconds,
                validate_tool_results=False,
                cache=None,
            ) as client:
                self._client = client
                self.last_error = None
                if not ready.done():
                    ready.set_result(None)
                await stop.wait()
        except Exception as error:
            self.last_error = f"{type(error).__name__}: {error}"
            logger.warning("Upstream %s failed: %s", self.server_id, self.last_error)
            if not ready.done():
                ready.set_exception(UpstreamError(f"server '{self.server_id}' is unavailable"))
        finally:
            self._client = None

    async def ensure(self) -> Client:
        """Return a connected client, connecting first when necessary."""
        async with self._lock:
            if self._client is not None:
                return self._client
            await self._shutdown()
            ready: asyncio.Future[None] = asyncio.get_running_loop().create_future()
            self._stop = asyncio.Event()
            self._owner = asyncio.create_task(self._own(ready, self._stop), name=f"upstream-{self.server_id}")
            try:
                await asyncio.wait_for(ready, self.limits.connect_timeout_seconds)
            except TimeoutError as error:
                self.last_error = "connection timed out"
                await self._shutdown()
                raise UpstreamError(f"server '{self.server_id}' did not answer in time") from error
            client = self._client
            if client is None:
                raise UpstreamError(f"server '{self.server_id}' closed the connection")
            return client

    async def _shutdown(self) -> None:
        owner, self._owner = self._owner, None
        self._client = None
        if owner is None:
            return
        self._stop.set()
        _, running = await asyncio.wait({owner}, timeout=8)
        if running:
            owner.cancel()
            await asyncio.wait({owner}, timeout=2)

    async def close(self) -> None:
        async with self._lock:
            await self._shutdown()

    def _disconnected(self, error: Exception) -> None:
        self.last_error = f"{type(error).__name__}: {error}"
        self._client = None
        self._stop.set()

    async def list_tools(self) -> list[ToolSpec]:
        client = await self.ensure()
        tools: list[ToolSpec] = []
        cursor: str | None = None
        try:
            async with asyncio.timeout(self.limits.list_timeout_seconds):
                for _ in range(_MAX_PAGES):
                    page = await client.list_tools(cursor=cursor, cache_mode="refresh")
                    for tool in page.tools:
                        raw = tool.model_dump(mode="json", by_alias=True, exclude_none=True)
                        tools.append(
                            ToolSpec(
                                server=self.server_id,
                                name=tool.name,
                                title=tool.title,
                                description=tool.description or "",
                                input_schema=raw["inputSchema"],
                                output_schema=raw.get("outputSchema"),
                                annotations=raw.get("annotations"),
                            )
                        )
                    cursor = page.next_cursor
                    if cursor is None:
                        break
                else:
                    raise UpstreamError(f"server '{self.server_id}' returned too many pages of tools")
        except UpstreamError:
            raise
        except Exception as error:
            if isinstance(error, ConnectionClosedError):
                self._disconnected(error)
            self.last_error = f"{type(error).__name__}: {error}"
            raise UpstreamError(f"server '{self.server_id}' could not list its tools") from error
        names = [tool.name for tool in tools]
        if len(names) != len(set(names)) or len(names) > _MAX_TOOLS:
            self.last_error = "duplicate tool names or too many tools"
            raise UpstreamError(f"server '{self.server_id}' returned an ambiguous tool list")
        if sum(len(repr(tool)) for tool in tools) > _MAX_LIST_CHARACTERS:
            self.last_error = "tool list too large"
            raise UpstreamError(f"server '{self.server_id}' returned a tool list that is too large to inspect")
        return tools

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> CallToolResult:
        """Send one call, once. Any failure after sending means that the result is unknown.

        ``Client.call_tool`` would send the call again when the server asks for more input or reports
        a header mismatch. The session method raises instead, so one decision means one request.
        """
        client = await self.ensure()
        try:
            async with asyncio.timeout(self.limits.call_timeout_seconds):
                return await client.session.call_tool(name, arguments)
        except Exception as error:
            if isinstance(error, ConnectionClosedError):
                self._disconnected(error)
            # The message is written by the server and may quote result data, so it is not passed on.
            raise UpstreamResultUnknownError(type(error).__name__) from error
