# Enterprise assistant

**Business problem.** A company lets an assistant answer questions from its knowledge base. The same MCP server also offers personnel records and document deletion. The assistant should be useful without being able to reach either.

## Set-up

```text
analyst agent  →  MCP Shield  →  company server (stdio)
```

[policy.yaml](policy.yaml) allows the analyst role to use read-only tools of the company server and puts `company/get_employee_record` on the denylist. Deletion counts as `sensitive`, a class this role does not have. [config.yaml](config.yaml) connects the server.

## Run it

```powershell
python examples/enterprise-assistant/run.py
```

## Expected and actual result

| Agent request | Expected | Actual (29 December 2026) |
| --- | --- | --- |
| Search for "travel" | Runs | Runs |
| Public profile of employee E-100 | Runs, contains no salary | Runs, contains no salary |
| Personnel record of E-100 | Denied | `policy_denied`: The tool is on the denylist. |
| Delete document DOC-1 | Denied | `policy_denied`: Role 'analyst' may not use sensitive tools. |

The restricted tool is also missing from the tool list, so the model does not learn that it exists.

![Tool inventory with operation class and permitted roles](../../docs/assets/screenshots/tools.png)

*The same server in the dashboard of `mcp-shield demo`, which uses a larger policy.*

**Controls shown:** default deny, denylist, operation classes, filtered tool list, audit log.

## Limitations

The policy knows tools and argument values, not people. If a permitted tool returned sensitive text, the gateway would pass it on.
