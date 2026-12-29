# Use cases

Three scenarios were built and run with synthetic data. Each has its own README with set-up, expected result and actual result.

| Scenario | Risk | Control | Example |
| --- | --- | --- | --- |
| Internal knowledge assistant | Reads personnel files, deletes documents | Denylist and operation classes | [enterprise-assistant](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/examples/enterprise-assistant) |
| Refund agent | Refunds too much, or changes the amount after approval | Argument limits and bound approvals | [financial-operations](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/examples/financial-operations) |
| Third-party MCP server | Poisoned, misleading or colliding tools | Inspection and filtered tool lists | [untrusted-mcp-server](https://github.com/MiladMohammadi-AI/mcp-shield/tree/main/examples/untrusted-mcp-server) |

## Where it could fit

These uses follow from the features but have **not** been tried in practice:

- Coding assistants that use several community MCP servers
- Support agents that may read tickets but need approval to change accounts
- Research set-ups that need a log of every tool call an agent made

## Where it does not fit

- Agents with a shell or unrestricted network access, since they can go around the gateway
- Servers whose main risk is the text they return
- High-volume systems on several machines, since the gateway uses a local database
