# How to secure MCP tools

An MCP tool can harm you in three ways: its **description** manipulates the model, its **action** does something nobody wanted, or its **result** contains hostile text. MCP Shield covers the first two. This guide shows a sensible order of work.

**1. List what you have.** Run a scan over all configured servers:

```powershell
mcp-shield inspect -c shield.yaml
```

It prints each tool with its findings and exits with 1 if something is blocked, so it also works in a CI job.

**2. Remove what you do not need.** The safest tool is one the agent cannot see. Allow single tools by name, above all on servers you do not run yourself.

**3. Classify the rest.** Mark tools as `read_only`, `write` or `sensitive` in the [policy](../policies.md). Unlisted tools count as sensitive.

**4. Limit arguments.** Amounts, destinations and identifiers should have limits or patterns.

**5. Ask a person where damage cannot be undone.** See [human approval](human-approval.md).

**6. Close the side doors.** The agent must not reach the servers directly. Remove their entries from the client, and keep credentials for the servers only on the gateway.

**7. Handle results with care.** MCP Shield does not inspect them. Do not combine a tool that reads untrusted text with one that can send data out, unless a person approves the second.
