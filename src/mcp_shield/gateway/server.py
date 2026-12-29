"""MCP front end: presents the gateway to agents as an ordinary MCP server."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Callable
from typing import Any

from mcp.server.lowlevel import Server
from mcp.server.stdio import stdio_server
from mcp.server.streamable_http_manager import StreamableHTTPASGIApp
from mcp.server.transport_security import TransportSecuritySettings
from mcp.types import CallToolRequestParams, CallToolResult, ListToolsResult, TextContent, Tool, ToolAnnotations
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from mcp_shield import __version__
from mcp_shield.gateway.core import ShieldGateway
from mcp_shield.models import CallOutcome, Execution, Identity

APPROVAL_META_KEY = "io.github.mcp-shield/approval-id"
"""Optional ``_meta`` entry that names the approval a call wants to use."""

INSTRUCTIONS = (
    "Tools are provided through a security gateway. Some calls need human approval: the result then says "
    "approval_required, and the identical call can be sent again after a person has approved it."
)


def to_result(outcome: CallOutcome) -> CallToolResult:
    """Pass an executed result through unchanged; turn everything else into a structured error."""
    if outcome.result is not None and outcome.execution in (Execution.SUCCEEDED, Execution.TOOL_ERROR):
        return CallToolResult.model_validate(outcome.result)
    body = {
        "mcp_shield": {
            "decision": outcome.decision.value,
            "reason": outcome.reason.value,
            "message": outcome.message,
            "approval_id": outcome.approval_id,
            "correlation_id": outcome.correlation_id,
            "execution": outcome.execution.value,
        }
    }
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(body))], structured_content=body, is_error=True
    )


def build_server(gateway: ShieldGateway, identify: Callable[[Any], Identity]) -> Server[Any]:
    """Create the MCP server. ``identify`` maps a request context to an authenticated identity."""

    async def list_tools(ctx: Any, params: Any) -> ListToolsResult:
        records = await gateway.visible_tools(identify(ctx))
        return ListToolsResult(
            tools=[
                Tool(
                    name=record.spec.exposed_name,
                    title=record.spec.title,
                    description=record.spec.description,
                    input_schema=record.spec.input_schema,
                    output_schema=record.spec.output_schema,
                    annotations=ToolAnnotations.model_validate(record.spec.annotations)
                    if record.spec.annotations
                    else None,
                )
                for record in records
            ]
        )

    async def call_tool(ctx: Any, params: CallToolRequestParams) -> CallToolResult:
        approval_id = (ctx.meta or {}).get(APPROVAL_META_KEY)
        outcome = await gateway.call_tool(
            identify(ctx), params.name, params.arguments, str(approval_id) if approval_id is not None else None
        )
        return to_result(outcome)

    return Server(
        "mcp-shield",
        version=__version__,
        title="MCP Shield",
        instructions=INSTRUCTIONS,
        on_list_tools=list_tools,
        on_call_tool=call_tool,
    )


async def run_stdio(gateway: ShieldGateway, identity: Identity) -> None:
    server = build_server(gateway, lambda _: identity)
    async with stdio_server() as (reader, writer):
        await server.run(reader, writer, server.create_initialization_options())


class TokenTable[T]:
    """Looks up bearer tokens by digest, comparing every entry in constant time."""

    def __init__(self, tokens: dict[str, T]) -> None:
        self._entries = [(self._digest(token), principal) for token, principal in tokens.items()]

    @staticmethod
    def _digest(token: str) -> bytes:
        return hashlib.sha256(token.encode()).digest()

    def lookup(self, authorization: str | None) -> T | None:
        scheme, _, token = (authorization or "").partition(" ")
        if scheme.lower() != "bearer" or not token:
            return None
        wanted, found = self._digest(token.strip()), None
        for digest, principal in self._entries:
            if hmac.compare_digest(digest, wanted):
                found = principal
        return found


class AuthenticatedMcpApp:
    """ASGI wrapper that rejects requests without a valid client token before the SDK sees them."""

    def __init__(self, app: ASGIApp, tokens: TokenTable[Identity]) -> None:
        self._app = app
        self._tokens = tokens

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        headers = dict(scope.get("headers") or [])
        identity = self._tokens.lookup(headers.get(b"authorization", b"").decode("latin-1"))
        if identity is None:
            response = JSONResponse(
                {"error": "a valid client token is required"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
            await response(scope, receive, send)
            return
        scope.setdefault("state", {})["shield_identity"] = identity
        await self._app(scope, receive, send)


def _identity_from_request(ctx: Any) -> Identity:
    identity = ctx.request.scope["state"]["shield_identity"]
    if not isinstance(identity, Identity):
        raise PermissionError("request is not authenticated")
    return identity


def build_http_app(
    gateway: ShieldGateway, tokens: TokenTable[Identity], allowed_hosts: list[str]
) -> tuple[AuthenticatedMcpApp, Server[Any]]:
    """Build the Streamable HTTP endpoint. The caller must run ``server.session_manager.run()``."""
    server = build_server(gateway, _identity_from_request)
    hosts = [entry for host in allowed_hosts for entry in (host, f"{host}:*")]
    server.streamable_http_app(
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(
            enable_dns_rebinding_protection=True,
            allowed_hosts=hosts,
            allowed_origins=[f"{scheme}://{entry}" for scheme in ("http", "https") for entry in hosts],
        ),
    )
    return AuthenticatedMcpApp(StreamableHTTPASGIApp(server.session_manager), tokens), server
