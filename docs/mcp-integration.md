# MCP integration

## Connect an agent over stdio

Most desktop MCP clients accept a command. Replace the entries for your real servers with one entry for the gateway:

```json
{
  "mcpServers": {
    "shield": {
      "command": "C:/path/to/mcp-shield/.venv/Scripts/mcp-shield.exe",
      "args": ["stdio", "-c", "C:/path/to/shield.yaml", "--client", "support-agent"]
    }
  }
}
```

The client is identified by how the gateway was started, so no token is needed. To approve calls, run `mcp-shield serve` with the same configuration file next to it. Both processes share the database, and decisions made in one apply to the next call in the other.

## Connect an agent over HTTP

`mcp-shield serve` offers a Streamable HTTP endpoint at `/mcp`. Each agent sends its own token:

```text
Authorization: Bearer <token of this client>
```

With the Python SDK 2.x:

```python
import httpx2
from mcp import Client
from mcp.client.streamable_http import streamable_http_client

async with (
    httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}) as http,
    Client(streamable_http_client("http://127.0.0.1:8787/mcp", http_client=http)) as client,
):
    tools = await client.list_tools()
```

## Tool names

The agent sees `server__tool`, for example `finance__issue_refund`. The prefix keeps two servers from claiming the same name. Policies use `server/tool`.

## What the agent receives

A permitted call returns the server's result unchanged. Any other outcome is an MCP tool result with `isError: true` and this JSON text:

```json
{
  "mcp_shield": {
    "decision": "require_approval",
    "reason": "approval_required",
    "message": "A human must approve this call. Send the identical call again after approval.",
    "approval_id": "apr_e18461bd8374447a8109"
  }
}
```

| `reason` | Meaning |
| --- | --- |
| `approval_required` | Held. Send the identical call again after approval |
| `approval_rejected`, `approval_expired`, `approval_already_used`, `approval_mismatch` | The approval cannot be used |
| `too_many_pending_approvals` | Too many open requests from this agent |
| `policy_denied` | No rule permits the call |
| `inspection_blocked`, `metadata_changed`, `tool_not_trusted` | A person must check the tool first |
| `unknown_tool`, `invalid_arguments` | The call itself is wrong |
| `upstream_unavailable` | The server could not be reached. Nothing ran |
| `upstream_error` | The server gave no result. The operation may have run |
| `internal_error` | The gateway failed and denied the call |

To name an approval explicitly, send its ID in the request's `_meta` under `io.github.mcp-shield/approval-id`. This is optional.

## Compatibility

Tested with the official Python SDK 2.4.1 as client and server, over stdio and Streamable HTTP, with protocol version 2026-07-28 and the older handshake. Other clients should work, but they have not been tested.

Only tools are forwarded. Resources, prompts, sampling and elicitation are not available through the gateway.
