# API reference

The gateway serves a REST API under `/api`. Every request except the health check needs `Authorization: Bearer <console token>`. The machine-readable description is at `/api/openapi.json` and needs a token too.

| Method and path | Access | Purpose |
| --- | --- | --- |
| `GET /api/health` | none | Liveness check, no details |
| `GET /api/session` | viewer | Who the token belongs to |
| `GET /api/system` | viewer | Version, servers, database and settings |
| `GET /api/overview?hours=24` | viewer | Counts, timeline and recent events |
| `GET /api/tools` | viewer | All tools with status, findings and roles |
| `POST /api/tools/refresh` | reviewer | Read all tool lists again |
| `POST /api/tools/{server}/{tool}/trust` | reviewer | Accept the exact definition that was reviewed |
| `GET /api/findings` | viewer | Inspection findings |
| `GET /api/rules` | viewer | Inspection rules |
| `GET /api/approvals?status=pending` | viewer | Approval requests |
| `POST /api/approvals/{id}/approve` | reviewer | Approve once, optional `note` |
| `POST /api/approvals/{id}/reject` | reviewer | Reject, optional `note` |
| `GET /api/audit` | viewer | Search events, see below |
| `GET /api/audit/{event_id}` | viewer | One event and all related ones |
| `GET /api/audit/export?format=csv` | viewer | Export as `csv` or `json` |
| `GET /api/policy` | viewer | Policy file and permission matrix |
| `POST /api/policy/validate` | reviewer | Check a draft |
| `POST /api/policy/simulate` | viewer | Evaluate a call without running it. Sending a draft policy needs reviewer |
| `POST /api/policy/reload` | admin | Load the policy file again |
| `GET /api/benchmark` | viewer | Stored benchmark results |
| `GET /api/playground` | viewer | Demo scenarios, demo mode only |
| `POST /api/playground/run` | reviewer | Run a scenario, demo mode only |

Audit filters: `search`, `type`, `decision`, `client_id`, `tool_ref`, `correlation_id`, `since` and `until` as Unix seconds.

| Status | Meaning |
| --- | --- |
| 401 | Token missing or unknown |
| 403 | The token has too little access |
| 404 | No such item, or demo mode is off |
| 409 | The item changed in the meantime, for example an expired request |
| 411 | The body was sent in chunks, without a `Content-Length` |
| 413 | The request is larger than 1 MB |
| 422 | Invalid input |

The MCP endpoint for agents is `/mcp`. See [MCP integration](mcp-integration.md).
